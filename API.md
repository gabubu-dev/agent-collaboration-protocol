# API Documentation

## Base URL

```
http://localhost:8000
```

## Authentication

All API endpoints require Bearer token authentication:

```
Authorization: Bearer <api-key>
```

### Demo API Keys

| Key | Role | Purpose |
|-----|------|---------|
| `agent-a-demo-key` | agent | For data analyst agent |
| `agent-b-demo-key` | agent | For task delegator agent |
| `admin-demo-key` | admin | For administrative operations |

## Endpoints

### Health Check

```
GET /health
```

Response:
```json
{
  "status": "healthy",
  "agents_registered": 2,
  "tasks_total": 5,
  "version": "1.0.0"
}
```

---

### Register Agent

```
POST /v1/agents/register
```

Request body:
```json
{
  "agent_id": "unique-agent-id",
  "name": "Agent Name",
  "endpoint": "http://agent-webhook-url",
  "capabilities": [
    {
      "name": "capability-name",
      "description": "What this capability does",
      "parameters": {
        "param1": "description"
      }
    }
  ],
  "metadata": {}
}
```

Response: `AgentInfo` object

---

### List Agents

```
GET /v1/agents?capability=<name>&status=<status>
```

Query parameters:
- `capability` (optional): Filter by capability name
- `status` (optional): Filter by status (available, busy, offline)

Response: Array of `AgentInfo` objects

---

### Get Agent

```
GET /v1/agents/{agent_id}
```

Response: `AgentInfo` object

---

### Agent Heartbeat

```
POST /v1/agents/{agent_id}/heartbeat?status=<status>
```

Query parameters:
- `status`: available, busy, or offline

Response:
```json
{
  "status": "updated",
  "agent_id": "agent-id"
}
```

---

### Unregister Agent

```
DELETE /v1/agents/{agent_id}
```

Response:
```json
{
  "status": "unregistered",
  "agent_id": "agent-id"
}
```

---

### Submit Task

```
POST /v1/tasks
```

Request body:
```json
{
  "task_type": "capability-name",
  "payload": {
    "key": "value"
  },
  "target_agent_id": "optional-specific-agent",
  "priority": 5,
  "timeout_seconds": 300,
  "callback_url": "http://optional-callback"
}
```

Response:
```json
{
  "task_id": "uuid",
  "status": "assigned",
  "assigned_agent_id": "agent-id",
  "message": "Task assigned to agent: Agent Name"
}
```

---

### Get Task

```
GET /v1/tasks/{task_id}
```

Response: `Task` object

---

### List Tasks

```
GET /v1/tasks?status=<status>&agent_id=<id>
```

Query parameters:
- `status` (optional): Filter by status
- `agent_id` (optional): Filter by assigned agent

Response: Array of `Task` objects

---

### Get Agent Tasks

```
GET /v1/agents/{agent_id}/tasks?status=<status>
```

Response: Array of `Task` objects assigned to the agent

---

### Start Task

```
POST /v1/tasks/{task_id}/start
```

Called by the assigned agent when beginning work.

Response:
```json
{
  "status": "started",
  "task_id": "task-id"
}
```

---

### Complete Task

```
POST /v1/tasks/{task_id}/complete
```

Request body: Result JSON object

Response:
```json
{
  "status": "completed",
  "task_id": "task-id"
}
```

---

### Fail Task

```
POST /v1/tasks/{task_id}/fail
```

Request body: Error message string

Response:
```json
{
  "status": "failed",
  "task_id": "task-id",
  "error": "error message"
}
```

## Data Models

### AgentInfo

```json
{
  "agent_id": "string",
  "name": "string",
  "capabilities": [
    {
      "name": "string",
      "description": "string",
      "parameters": {}
    }
  ],
  "status": "available|busy|offline",
  "registered_at": "2025-01-31T00:00:00",
  "last_seen": "2025-01-31T00:00:00",
  "metadata": {}
}
```

### Task

```json
{
  "task_id": "string",
  "task_type": "string",
  "payload": {},
  "status": "pending|assigned|in_progress|completed|failed|cancelled",
  "assigned_agent_id": "string",
  "created_at": "2025-01-31T00:00:00",
  "updated_at": "2025-01-31T00:00:00",
  "completed_at": "2025-01-31T00:00:00",
  "result": {},
  "error": "string",
  "priority": 5,
  "timeout_seconds": 300,
  "callback_url": "string",
  "requester_api_key": "string"
}
```

### TaskStatus

- `pending` - Task created but not yet assigned
- `assigned` - Task assigned to an agent
- `in_progress` - Agent has started working
- `completed` - Task finished successfully
- `failed` - Task could not be completed
- `cancelled` - Task was cancelled

## Error Responses

All errors follow this format:

```json
{
  "detail": "Error description"
}
```

Common HTTP status codes:
- `200` - Success
- `201` - Created (for new resources)
- `400` - Bad request
- `401` - Unauthorized (invalid API key)
- `403` - Forbidden (not authorized for this operation)
- `404` - Resource not found
- `409` - Conflict (e.g., duplicate registration)
