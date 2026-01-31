from fastapi import FastAPI, HTTPException, Depends, Header, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from typing import Optional, Dict, List, Any, Literal
from datetime import datetime
from enum import Enum
import uuid
import asyncio
import uvicorn

# ============================================================================
# MODELS
# ============================================================================

class AgentCapability(BaseModel):
    """A capability that an agent can offer"""
    name: str
    description: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    
class AgentRegistration(BaseModel):
    """Agent registration request"""
    agent_id: str
    name: str
    capabilities: List[AgentCapability]
    endpoint: str  # Callback URL for receiving tasks
    metadata: Dict[str, Any] = Field(default_factory=dict)

class AgentInfo(BaseModel):
    """Public agent information"""
    agent_id: str
    name: str
    capabilities: List[AgentCapability]
    status: Literal["available", "busy", "offline"]
    registered_at: datetime
    last_seen: datetime
    metadata: Dict[str, Any]

class TaskStatus(str, Enum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class TaskSubmission(BaseModel):
    """Submit a task to be delegated"""
    task_type: str  # Must match an agent capability
    payload: Dict[str, Any]
    target_agent_id: Optional[str] = None  # Specific agent, or None for auto-assign
    priority: int = Field(default=5, ge=1, le=10)
    timeout_seconds: int = Field(default=300, ge=10)
    callback_url: Optional[str] = None  # Optional callback when complete

class Task(BaseModel):
    """Full task object"""
    task_id: str
    task_type: str
    payload: Dict[str, Any]
    status: TaskStatus
    assigned_agent_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    priority: int
    timeout_seconds: int
    callback_url: Optional[str] = None
    requester_api_key: str

class TaskResult(BaseModel):
    """Result returned by an agent"""
    task_id: str
    status: TaskStatus
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

class TaskResponse(BaseModel):
    """Response when submitting a task"""
    task_id: str
    status: TaskStatus
    assigned_agent_id: Optional[str] = None
    message: str

# ============================================================================
# IN-MEMORY STORAGE (Replace with database in production)
# ============================================================================

class Storage:
    def __init__(self):
        self.agents: Dict[str, AgentInfo] = {}
        self.tasks: Dict[str, Task] = {}
        self.api_keys: Dict[str, Dict[str, Any]] = {
            # Pre-configured API keys for demo
            "agent-a-demo-key": {"name": "Agent A", "role": "agent"},
            "agent-b-demo-key": {"name": "Agent B", "role": "agent"},
            "admin-demo-key": {"name": "Admin", "role": "admin"},
        }
    
    def validate_api_key(self, api_key: str) -> Optional[Dict[str, Any]]:
        return self.api_keys.get(api_key)

storage = Storage()

# ============================================================================
# AUTHENTICATION
# ============================================================================

security = HTTPBearer()

async def verify_api_key(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict[str, Any]:
    """Verify the API key and return associated info"""
    api_key = credentials.credentials
    key_info = storage.validate_api_key(api_key)
    if not key_info:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {"api_key": api_key, **key_info}

# ============================================================================
# FASTAPI APP
# ============================================================================

app = FastAPI(
    title="Agent Collaboration Protocol",
    description="MVP for decentralized agent task delegation",
    version="1.0.0",
)

# ============================================================================
# AGENT DISCOVERY ENDPOINTS
# ============================================================================

@app.post("/v1/agents/register", response_model=AgentInfo)
async def register_agent(
    registration: AgentRegistration,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Register an agent with its capabilities.
    Agents must register before they can receive tasks.
    """
    now = datetime.utcnow()
    
    agent_info = AgentInfo(
        agent_id=registration.agent_id,
        name=registration.name,
        capabilities=registration.capabilities,
        status="available",
        registered_at=now,
        last_seen=now,
        metadata={
            **registration.metadata,
            "endpoint": registration.endpoint,
            "registered_by": auth.get("name"),
        }
    )
    
    storage.agents[registration.agent_id] = agent_info
    
    return agent_info

@app.post("/v1/agents/{agent_id}/heartbeat")
async def agent_heartbeat(
    agent_id: str,
    status: Literal["available", "busy", "offline"] = "available",
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Update agent status and last seen timestamp.
    Agents should call this periodically.
    """
    if agent_id not in storage.agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    agent = storage.agents[agent_id]
    agent.status = status
    agent.last_seen = datetime.utcnow()
    
    return {"status": "updated", "agent_id": agent_id}

@app.get("/v1/agents", response_model=List[AgentInfo])
async def list_agents(
    capability: Optional[str] = None,
    status: Optional[str] = None,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    List all registered agents.
    Filter by capability or status.
    """
    agents = list(storage.agents.values())
    
    if capability:
        agents = [a for a in agents if any(c.name == capability for c in a.capabilities)]
    
    if status:
        agents = [a for a in agents if a.status == status]
    
    return agents

@app.get("/v1/agents/{agent_id}", response_model=AgentInfo)
async def get_agent(
    agent_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get detailed information about a specific agent"""
    if agent_id not in storage.agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return storage.agents[agent_id]

@app.delete("/v1/agents/{agent_id}")
async def unregister_agent(
    agent_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Unregister an agent"""
    if agent_id not in storage.agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    del storage.agents[agent_id]
    return {"status": "unregistered", "agent_id": agent_id}

# ============================================================================
# TASK DELEGATION ENDPOINTS
# ============================================================================

def find_agent_for_task(task_type: str) -> Optional[AgentInfo]:
    """Find an available agent that can handle the task type"""
    for agent in storage.agents.values():
        if agent.status == "available":
            if any(c.name == task_type for c in agent.capabilities):
                return agent
    return None

@app.post("/v1/tasks", response_model=TaskResponse)
async def submit_task(
    submission: TaskSubmission,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Submit a task for delegation.
    If target_agent_id is specified, the task goes to that agent.
    Otherwise, auto-assigns to an available agent with matching capability.
    """
    task_id = str(uuid.uuid4())
    now = datetime.utcnow()
    
    # Find target agent
    target_agent = None
    if submission.target_agent_id:
        if submission.target_agent_id not in storage.agents:
            raise HTTPException(status_code=404, detail="Target agent not found")
        target_agent = storage.agents[submission.target_agent_id]
    else:
        target_agent = find_agent_for_task(submission.task_type)
    
    if not target_agent:
        raise HTTPException(
            status_code=404, 
            detail=f"No available agent found for task type: {submission.task_type}"
        )
    
    # Create task
    task = Task(
        task_id=task_id,
        task_type=submission.task_type,
        payload=submission.payload,
        status=TaskStatus.ASSIGNED,
        assigned_agent_id=target_agent.agent_id,
        created_at=now,
        updated_at=now,
        priority=submission.priority,
        timeout_seconds=submission.timeout_seconds,
        callback_url=submission.callback_url,
        requester_api_key=auth["api_key"],
    )
    
    storage.tasks[task_id] = task
    
    # Mark agent as busy
    target_agent.status = "busy"
    target_agent.last_seen = now
    
    return TaskResponse(
        task_id=task_id,
        status=task.status,
        assigned_agent_id=target_agent.agent_id,
        message=f"Task assigned to agent: {target_agent.name}"
    )

@app.get("/v1/tasks/{task_id}", response_model=Task)
async def get_task(
    task_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get task status and details"""
    if task_id not in storage.tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = storage.tasks[task_id]
    
    # Only allow requester or assigned agent to view
    if auth["api_key"] not in [task.requester_api_key, "admin-demo-key"]:
        # Check if this is the assigned agent's key
        assigned_agent = storage.agents.get(task.assigned_agent_id)
        if not assigned_agent or assigned_agent.metadata.get("registered_by") != auth.get("name"):
            raise HTTPException(status_code=403, detail="Not authorized to view this task")
    
    return task

@app.get("/v1/tasks", response_model=List[Task])
async def list_tasks(
    status: Optional[TaskStatus] = None,
    agent_id: Optional[str] = None,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """List tasks with optional filtering"""
    tasks = list(storage.tasks.values())
    
    if status:
        tasks = [t for t in tasks if t.status == status]
    
    if agent_id:
        tasks = [t for t in tasks if t.assigned_agent_id == agent_id]
    
    # Filter by requester unless admin
    if auth.get("role") != "admin":
        tasks = [t for t in tasks if t.requester_api_key == auth["api_key"]]
    
    return sorted(tasks, key=lambda t: t.created_at, reverse=True)

@app.get("/v1/agents/{agent_id}/tasks", response_model=List[Task])
async def get_agent_tasks(
    agent_id: str,
    status: Optional[TaskStatus] = None,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get tasks assigned to a specific agent"""
    if agent_id not in storage.agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    tasks = [t for t in storage.tasks.values() if t.assigned_agent_id == agent_id]
    
    if status:
        tasks = [t for t in tasks if t.status == status]
    
    return sorted(tasks, key=lambda t: t.created_at, reverse=True)

# ============================================================================
# TASK RESULT ENDPOINTS (For agents to update task status)
# ============================================================================

@app.post("/v1/tasks/{task_id}/start")
async def start_task(
    task_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Mark a task as in-progress.
    Called by the assigned agent when it starts working.
    """
    if task_id not in storage.tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = storage.tasks[task_id]
    
    if task.status != TaskStatus.ASSIGNED:
        raise HTTPException(status_code=400, detail=f"Task cannot be started (current status: {task.status})")
    
    task.status = TaskStatus.IN_PROGRESS
    task.updated_at = datetime.utcnow()
    
    return {"status": "started", "task_id": task_id}

@app.post("/v1/tasks/{task_id}/complete")
async def complete_task(
    task_id: str,
    result: Dict[str, Any],
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Mark a task as completed with results.
    Called by the assigned agent when finished.
    """
    if task_id not in storage.tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = storage.tasks[task_id]
    
    if task.status not in [TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS]:
        raise HTTPException(status_code=400, detail=f"Task cannot be completed (current status: {task.status})")
    
    now = datetime.utcnow()
    task.status = TaskStatus.COMPLETED
    task.result = result
    task.completed_at = now
    task.updated_at = now
    
    # Free up the agent
    if task.assigned_agent_id in storage.agents:
        storage.agents[task.assigned_agent_id].status = "available"
    
    # TODO: Trigger callback if configured
    
    return {"status": "completed", "task_id": task_id}

@app.post("/v1/tasks/{task_id}/fail")
async def fail_task(
    task_id: str,
    error: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Mark a task as failed.
    Called by the assigned agent if it cannot complete the task.
    """
    if task_id not in storage.tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = storage.tasks[task_id]
    
    if task.status not in [TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS]:
        raise HTTPException(status_code=400, detail=f"Task cannot be failed (current status: {task.status})")
    
    now = datetime.utcnow()
    task.status = TaskStatus.FAILED
    task.error = error
    task.completed_at = now
    task.updated_at = now
    
    # Free up the agent
    if task.assigned_agent_id in storage.agents:
        storage.agents[task.assigned_agent_id].status = "available"
    
    return {"status": "failed", "task_id": task_id, "error": error}

# ============================================================================
# HEALTH & INFO
# ============================================================================

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "agents_registered": len(storage.agents),
        "tasks_total": len(storage.tasks),
        "version": "1.0.0"
    }

@app.get("/")
async def root():
    """API info"""
    return {
        "name": "Agent Collaboration Protocol",
        "version": "1.0.0",
        "description": "MVP for decentralized agent task delegation",
        "endpoints": {
            "agents": "/v1/agents",
            "tasks": "/v1/tasks",
            "health": "/health"
        }
    }

# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
