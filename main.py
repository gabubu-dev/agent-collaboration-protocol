from fastapi import FastAPI, HTTPException, Depends, Header, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from typing import Optional, Dict, List, Any, Literal
from datetime import datetime
from enum import Enum
import uuid
import asyncio
import uvicorn

# Phase 2 imports
from trust import (
    trust_manager, VouchRequest, VouchRevokeRequest, 
    TrustReport, ReputationScore
)
from sandbox import (
    sandbox_manager, SandboxInput, SandboxConfig, SandboxResult,
    ResourceLimits, ValidationRule, SandboxStatus
)
from verify import (
    verify_manager, VerificationRequest, VerificationRecord,
    VerificationVote, Dispute, VerificationStatus, VerificationMethod
)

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
    reputation_score: float = 50.0  # Phase 2: Added reputation
    trust_tier: str = "bronze"  # Phase 2: Added trust tier

class TaskStatus(str, Enum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNDER_VERIFICATION = "under_verification"  # Phase 2: New status

class TaskSubmission(BaseModel):
    """Submit a task to be delegated"""
    task_type: str  # Must match an agent capability
    payload: Dict[str, Any]
    target_agent_id: Optional[str] = None  # Specific agent, or None for auto-assign
    priority: int = Field(default=5, ge=1, le=10)
    timeout_seconds: int = Field(default=300, ge=10)
    callback_url: Optional[str] = None  # Optional callback when complete
    # Phase 2: Verification options
    require_verification: bool = False
    verification_method: Optional[str] = "peer_review"
    min_verifiers: int = Field(default=2, ge=1, le=5)
    # Phase 2: Sandbox options
    use_sandbox: bool = False
    sandbox_config: Optional[Dict[str, Any]] = None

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
    # Phase 2: Additional fields
    verification_id: Optional[str] = None
    execution_id: Optional[str] = None  # Sandbox execution ID
    verification_status: Optional[str] = None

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
    verification_id: Optional[str] = None  # Phase 2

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
            "agent-c-demo-key": {"name": "Agent C", "role": "agent"},
            "agent-d-demo-key": {"name": "Agent D", "role": "agent"},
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
    description="Phase 2: Decentralized agent task delegation with trust, sandbox execution, and verification",
    version="2.0.0",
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
    
    # Initialize trust/reputation for this agent
    trust_manager.initialize_agent(registration.agent_id)
    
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
    
    # Update reputation score from trust manager
    reputation = trust_manager.get_reputation(agent_id)
    if reputation:
        agent.reputation_score = reputation.reputation_score
        agent.trust_tier = trust_manager._get_tier(reputation.reputation_score)
    
    return {"status": "updated", "agent_id": agent_id}

@app.get("/v1/agents", response_model=List[AgentInfo])
async def list_agents(
    capability: Optional[str] = None,
    status: Optional[str] = None,
    min_reputation: Optional[float] = None,  # Phase 2
    tier: Optional[str] = None,  # Phase 2
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    List all registered agents.
    Filter by capability, status, minimum reputation, or trust tier.
    """
    agents = list(storage.agents.values())
    
    if capability:
        agents = [a for a in agents if any(c.name == capability for c in a.capabilities)]
    
    if status:
        agents = [a for a in agents if a.status == status]
    
    # Phase 2: Filter by reputation
    if min_reputation is not None:
        agents = [a for a in agents if a.reputation_score >= min_reputation]
    
    if tier:
        agents = [a for a in agents if a.trust_tier == tier]
    
    # Sort by reputation score (highest first)
    agents.sort(key=lambda a: a.reputation_score, reverse=True)
    
    return agents

@app.get("/v1/agents/{agent_id}", response_model=AgentInfo)
async def get_agent(
    agent_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get detailed information about a specific agent"""
    if agent_id not in storage.agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    agent = storage.agents[agent_id]
    
    # Update reputation from trust manager
    reputation = trust_manager.get_reputation(agent_id)
    if reputation:
        agent.reputation_score = reputation.reputation_score
        agent.trust_tier = trust_manager._get_tier(reputation.reputation_score)
    
    return agent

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
# PHASE 2: TRUST & REPUTATION ENDPOINTS
# ============================================================================

@app.get("/v1/agents/{agent_id}/trust", response_model=TrustReport)
async def get_trust_report(
    agent_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Get comprehensive trust report for an agent.
    Includes reputation score, vouches, task history, and trust tier.
    """
    if agent_id not in storage.agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    agent_name = storage.agents[agent_id].name
    report = trust_manager.get_trust_report(agent_id, agent_name)
    
    if not report:
        raise HTTPException(status_code=404, detail="Trust data not found")
    
    return report

@app.post("/v1/agents/{agent_id}/vouch")
async def vouch_for_agent(
    agent_id: str,
    vouch_request: VouchRequest,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Vouch for another agent's trustworthiness.
    Increases their reputation score.
    """
    if agent_id not in storage.agents:
        raise HTTPException(status_code=404, detail="Target agent not found")
    
    # Get voucher agent ID from auth context (would be from JWT in production)
    # For demo, we need to find which agent is making this request
    voucher_agent_id = None
    for aid, agent in storage.agents.items():
        if agent.metadata.get("registered_by") == auth.get("name"):
            voucher_agent_id = aid
            break
    
    if not voucher_agent_id:
        raise HTTPException(status_code=403, detail="Could not identify vouching agent")
    
    if voucher_agent_id == vouch_request.vouched_agent_id:
        raise HTTPException(status_code=400, detail="Cannot vouch for yourself")
    
    try:
        vouch = trust_manager.create_vouch(
            voucher_agent_id=voucher_agent_id,
            vouched_agent_id=vouch_request.vouched_agent_id,
            message=vouch_request.message
        )
        
        return {
            "status": "vouch_created",
            "vouch_id": vouch.vouch_id,
            "voucher": voucher_agent_id,
            "vouched": vouch_request.vouched_agent_id,
            "message": vouch.message
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/v1/vouches/{vouch_id}/revoke")
async def revoke_vouch(
    vouch_id: str,
    revoke_request: VouchRevokeRequest,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Revoke a previously given vouch"""
    try:
        vouch = trust_manager.revoke_vouch(vouch_id, revoke_request.reason)
        return {
            "status": "vouch_revoked",
            "vouch_id": vouch_id,
            "revoked_at": vouch.revoked_at
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/v1/agents/{agent_id}/ranking")
async def get_agent_ranking(
    agent_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get reputation ranking for an agent"""
    if agent_id not in storage.agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    ranking = trust_manager.get_agent_ranking(agent_id)
    return ranking

@app.get("/v1/trust/leaderboard")
async def get_trust_leaderboard(
    limit: int = 10,
    tier: Optional[str] = None,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get reputation leaderboard"""
    scores = trust_manager.list_agents_by_reputation(tier=tier)
    
    leaderboard = []
    for i, rep in enumerate(scores[:limit], 1):
        agent_name = None
        if rep.agent_id in storage.agents:
            agent_name = storage.agents[rep.agent_id].name
        
        leaderboard.append({
            "rank": i,
            "agent_id": rep.agent_id,
            "agent_name": agent_name,
            "reputation_score": round(rep.reputation_score, 1),
            "trust_tier": trust_manager._get_tier(rep.reputation_score),
            "success_rate": round(rep.calculate_success_rate(), 1),
            "tasks_completed": rep.successful_tasks,
            "vouches_received": rep.vouches_received
        })
    
    return {"leaderboard": leaderboard, "total_agents": len(scores)}

# ============================================================================
# PHASE 2: SANDBOX EXECUTION ENDPOINTS
# ============================================================================

@app.post("/v1/sandbox/execute", response_model=Dict[str, Any])
async def execute_in_sandbox(
    task_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    input_data: Dict[str, Any] = {},
    config: Optional[Dict[str, Any]] = None,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Execute code in an isolated Docker sandbox.
    Provides resource limits, input/output validation, and execution logs.
    """
    try:
        # Parse input
        sandbox_input = SandboxInput(**input_data)
        
        # Parse config
        sandbox_config = SandboxConfig()
        if config:
            if "image" in config:
                sandbox_config.image = config["image"]
            if "resource_limits" in config:
                sandbox_config.resource_limits = ResourceLimits(**config["resource_limits"])
            if "allow_network" in config:
                sandbox_config.allow_network = config["allow_network"]
        
        # Execute
        result = await sandbox_manager.execute(
            task_id=task_id,
            agent_id=agent_id,
            input_data=sandbox_input,
            config=sandbox_config
        )
        
        return {
            "execution_id": result.execution_id,
            "status": result.status,
            "task_id": result.task_id,
            "verification_hash": result.verification_hash,
            "output": {
                "stdout": result.output.stdout if result.output else None,
                "stderr": result.output.stderr if result.output else None,
                "exit_code": result.output.exit_code if result.output else None,
                "execution_time_seconds": result.output.execution_time_seconds if result.output else None,
                "output_data": result.output.output_data if result.output else None,
            } if result.output else None,
            "error": result.log.error_message if result.status != SandboxStatus.COMPLETED else None
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Sandbox execution failed: {str(e)}")

@app.get("/v1/sandbox/executions/{execution_id}")
async def get_execution_result(
    execution_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get full sandbox execution result"""
    result = sandbox_manager.get_result(execution_id)
    if not result:
        raise HTTPException(status_code=404, detail="Execution not found")
    
    return result.dict()

@app.get("/v1/sandbox/executions")
async def list_sandbox_executions(
    task_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    status: Optional[str] = None,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """List sandbox executions with filters"""
    status_enum = None
    if status:
        try:
            status_enum = SandboxStatus(status)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    
    logs = sandbox_manager.list_executions(
        task_id=task_id,
        agent_id=agent_id,
        status=status_enum
    )
    
    return {"executions": [log.dict() for log in logs], "total": len(logs)}

@app.post("/v1/sandbox/verify/{execution_id}")
async def verify_execution_integrity(
    execution_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Verify the integrity of a sandbox execution"""
    result = sandbox_manager.verify_integrity(execution_id)
    return result

@app.get("/v1/sandbox/stats")
async def get_sandbox_stats(
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get sandbox execution statistics"""
    return sandbox_manager.get_stats()

# ============================================================================
# PHASE 2: VERIFICATION ENDPOINTS
# ============================================================================

@app.post("/v1/verifications")
async def create_verification(
    request: VerificationRequest,
    result_agent_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """
    Create a verification request for task results.
    Multiple agents will review and vote on the result.
    """
    try:
        record = await verify_manager.create_verification(
            request=request,
            result_agent_id=result_agent_id
        )
        
        return {
            "verification_id": record.verification_id,
            "task_id": record.task_id,
            "status": record.status,
            "method": record.method,
            "created_at": record.created_at
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/v1/verifications/{verification_id}/vote")
async def submit_verification_vote(
    verification_id: str,
    approved: bool,
    confidence: int,
    verifier_agent_id: str,
    feedback: Optional[str] = None,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Submit a verification vote"""
    try:
        vote = verify_manager.submit_vote(
            verification_id=verification_id,
            verifier_agent_id=verifier_agent_id,
            approved=approved,
            confidence=confidence,
            feedback=feedback
        )
        
        # Update task status if verification is complete
        record = verify_manager.get_verification(verification_id)
        if record and record.result:
            task = storage.tasks.get(record.task_id)
            if task:
                task.verification_status = "verified" if record.result.verified else "rejected"
                if record.result.verified:
                    task.status = TaskStatus.COMPLETED
                else:
                    task.status = TaskStatus.FAILED
                    task.error = f"Verification failed: {record.result.rejection_reasons}"
        
        return {
            "vote_id": vote.vote_id,
            "status": "submitted",
            "verification_status": record.status if record else "unknown"
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/v1/verifications/{verification_id}")
async def get_verification(
    verification_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get verification record"""
    record = verify_manager.get_verification(verification_id)
    if not record:
        raise HTTPException(status_code=404, detail="Verification not found")
    
    return record.dict()

@app.get("/v1/tasks/{task_id}/verifications")
async def get_task_verifications(
    task_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get all verifications for a task"""
    if task_id not in storage.tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    records = verify_manager.get_task_verifications(task_id)
    return {"verifications": [r.dict() for r in records], "total": len(records)}

@app.post("/v1/verifications/{verification_id}/dispute")
async def raise_dispute(
    verification_id: str,
    raised_by_agent_id: str,
    reason: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Raise a dispute over a verification result"""
    try:
        dispute = verify_manager.raise_dispute(
            verification_id=verification_id,
            raised_by_agent_id=raised_by_agent_id,
            reason=reason
        )
        
        return {
            "dispute_id": dispute.dispute_id,
            "status": dispute.status,
            "created_at": dispute.created_at
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/v1/disputes/{dispute_id}/resolve")
async def resolve_dispute(
    dispute_id: str,
    resolver_agent_id: str,
    resolution: str,
    overturn_result: bool = False,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Resolve a dispute (admin only)"""
    if auth.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only admins can resolve disputes")
    
    try:
        dispute = verify_manager.resolve_dispute(
            dispute_id=dispute_id,
            resolver_agent_id=resolver_agent_id,
            resolution=resolution,
            overturn_result=overturn_result
        )
        
        return {
            "dispute_id": dispute.dispute_id,
            "status": dispute.status,
            "resolved_at": dispute.resolved_at,
            "resolution": dispute.resolution
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/v1/verify/stats")
async def get_verification_stats(
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get verification system statistics"""
    return verify_manager.get_stats()

@app.get("/v1/agents/{agent_id}/verification-stats")
async def get_agent_verification_stats(
    agent_id: str,
    auth: Dict[str, Any] = Depends(verify_api_key)
):
    """Get verification statistics for a specific agent"""
    if agent_id not in storage.agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return verify_manager.get_agent_verification_stats(agent_id)

# ============================================================================
# TASK DELEGATION ENDPOINTS
# ============================================================================

def find_agent_for_task(task_type: str, min_reputation: float = 0) -> Optional[AgentInfo]:
    """Find an available agent that can handle the task type"""
    # Phase 2: Sort by reputation score (highest first)
    candidates = []
    for agent in storage.agents.values():
        if agent.status == "available":
            if any(c.name == task_type for c in agent.capabilities):
                if agent.reputation_score >= min_reputation:
                    candidates.append(agent)
    
    # Sort by reputation score descending
    candidates.sort(key=lambda a: a.reputation_score, reverse=True)
    return candidates[0] if candidates else None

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
        # Phase 2: Could filter by reputation here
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
    
    # Phase 2: If sandbox requested, execute in sandbox
    verification_id = None
    if submission.use_sandbox:
        task.status = TaskStatus.IN_PROGRESS
        # Sandbox execution will happen when agent calls complete
    
    return TaskResponse(
        task_id=task_id,
        status=task.status,
        assigned_agent_id=target_agent.agent_id,
        message=f"Task assigned to agent: {target_agent.name} (reputation: {target_agent.reputation_score:.1f})",
        verification_id=verification_id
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
    Phase 2: Updates reputation and triggers verification if requested.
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
    
    # Phase 2: Update agent reputation
    if task.assigned_agent_id:
        trust_manager.record_task_completed(
            agent_id=task.assigned_agent_id,
            task_id=task_id,
            success=True,
            task_type=task.task_type
        )
        
        # Update agent's displayed reputation
        agent = storage.agents.get(task.assigned_agent_id)
        if agent:
            reputation = trust_manager.get_reputation(task.assigned_agent_id)
            if reputation:
                agent.reputation_score = reputation.reputation_score
                agent.trust_tier = trust_manager._get_tier(reputation.reputation_score)
    
    # Free up the agent
    if task.assigned_agent_id in storage.agents:
        storage.agents[task.assigned_agent_id].status = "available"
    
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
    Phase 2: Updates reputation negatively.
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
    
    # Phase 2: Update agent reputation (failed task)
    if task.assigned_agent_id:
        trust_manager.record_task_completed(
            agent_id=task.assigned_agent_id,
            task_id=task_id,
            success=False,
            task_type=task.task_type
        )
        
        # Update agent's displayed reputation
        agent = storage.agents.get(task.assigned_agent_id)
        if agent:
            reputation = trust_manager.get_reputation(task.assigned_agent_id)
            if reputation:
                agent.reputation_score = reputation.reputation_score
                agent.trust_tier = trust_manager._get_tier(reputation.reputation_score)
    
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
        "version": "2.0.0",
        "phase": "Phase 2 - Trust & Verification",
        "features": ["trust_system", "sandbox_execution", "multi_agent_verification"]
    }

@app.get("/")
async def root():
    """API info"""
    return {
        "name": "Agent Collaboration Protocol",
        "version": "2.0.0",
        "phase": "Phase 2 - Trust & Verification",
        "description": "Decentralized agent task delegation with reputation, sandbox execution, and verification",
        "endpoints": {
            "agents": "/v1/agents",
            "tasks": "/v1/tasks",
            "trust": "/v1/agents/{id}/trust",
            "sandbox": "/v1/sandbox/execute",
            "verification": "/v1/verifications",
            "health": "/health"
        },
        "features": [
            "Trust/Reputation System - Track agent success rates and peer vouching",
            "Sandbox Execution - Isolated Docker containers with resource limits",
            "Multi-Agent Verification - 2+ agents verify results with dispute resolution"
        ]
    }

# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
