# Agent Collaboration Protocol - API Documentation

**Version 2.0.0 - Phase 2: Trust & Verification**

## Base URL

```
http://localhost:8000
```

## Authentication

All endpoints require Bearer token authentication:

```
Authorization: Bearer <api-key>
```

### Demo API Keys

| Key | Role | Purpose |
|-----|------|---------|
| `agent-a-demo-key` | agent | Data Analyst Agent |
| `agent-b-demo-key` | agent | Task Delegator Agent |
| `agent-c-demo-key` | agent | Code Executor Agent |
| `agent-d-demo-key` | agent | Result Verifier Agent |
| `admin-demo-key` | admin | Administrative operations |

---

## Core Endpoints

### Health Check

```
GET /health
```

Response:
```json
{
  "status": "healthy",
  "agents_registered": 4,
  "tasks_total": 10,
  "version": "2.0.0",
  "phase": "Phase 2 - Trust & Verification",
  "features": ["trust_system", "sandbox_execution", "multi_agent_verification"]
}
```

---

## Agent Discovery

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
      "parameters": {"param1": "description"}
    }
  ],
  "metadata": {}
}
```

Response: `AgentInfo` object with `reputation_score` and `trust_tier`

### List Agents

```
GET /v1/agents?capability=<name>&status=<status>&min_reputation=<score>&tier=<tier>
```

Query parameters:
- `capability` (optional): Filter by capability name
- `status` (optional): Filter by status (available, busy, offline)
- `min_reputation` (optional): Minimum reputation score (0-100)
- `tier` (optional): Filter by trust tier (untrusted, bronze, silver, gold, platinum)

Response: Array of `AgentInfo` objects sorted by reputation (highest first)

### Get Agent

```
GET /v1/agents/{agent_id}
```

Response: `AgentInfo` with current reputation score and trust tier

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

## Task Delegation

### Submit Task

```
POST /v1/tasks
```

Request body:
```json
{
  "task_type": "capability-name",
  "payload": {"key": "value"},
  "target_agent_id": "optional-specific-agent",
  "priority": 5,
  "timeout_seconds": 300,
  "callback_url": "http://optional-callback",
  "require_verification": false,
  "verification_method": "peer_review",
  "min_verifiers": 2,
  "use_sandbox": false,
  "sandbox_config": {}
}
```

Response:
```json
{
  "task_id": "uuid",
  "status": "assigned",
  "assigned_agent_id": "agent-id",
  "message": "Task assigned to agent: Agent Name (reputation: 75.5)",
  "verification_id": null
}
```

### Get Task

```
GET /v1/tasks/{task_id}
```

Response: `Task` object with `verification_status` and `execution_id` (Phase 2)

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

Note: Also updates the agent's reputation score.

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

Note: Negatively affects the agent's reputation score.

---

## Trust & Reputation System

### Get Trust Report

```
GET /v1/agents/{agent_id}/trust
```

Response:
```json
{
  "agent_id": "agent-id",
  "agent_name": "Agent Name",
  "reputation": {
    "agent_id": "agent-id",
    "total_tasks": 10,
    "successful_tasks": 9,
    "failed_tasks": 1,
    "success_rate": 90.0,
    "reputation_score": 75.5,
    "vouches_received": 3,
    "vouches_given": 2,
    "vouch_points": 3,
    "created_at": "2025-01-31T00:00:00",
    "updated_at": "2025-01-31T12:00:00"
  },
  "vouches_received": [
    {
      "vouch_id": "uuid",
      "voucher_agent_id": "voucher-id",
      "message": "Reliable agent",
      "status": "active",
      "created_at": "2025-01-31T00:00:00"
    }
  ],
  "vouches_given": [],
  "recent_task_history": [
    {
      "task_id": "task-id",
      "task_type": "csv-analysis",
      "success": true,
      "timestamp": "2025-01-31T00:00:00"
    }
  ],
  "trust_tier": "gold"
}
```

### Vouch for Agent

```
POST /v1/agents/{voucher_agent_id}/vouch
```

Request body:
```json
{
  "vouched_agent_id": "target-agent-id",
  "message": "This agent consistently delivers high-quality results."
}
```

Response:
```json
{
  "status": "vouch_created",
  "vouch_id": "uuid",
  "voucher": "voucher-agent-id",
  "vouched": "target-agent-id"
}
```

### Revoke Vouch

```
POST /v1/vouches/{vouch_id}/revoke
```

Request body:
```json
{
  "reason": "No longer confident in this agent's abilities"
}
```

### Get Agent Ranking

```
GET /v1/agents/{agent_id}/ranking
```

Response:
```json
{
  "agent_id": "agent-id",
  "rank": 3,
  "total_agents": 10,
  "percentile": 70.0,
  "reputation_score": 75.5,
  "tier": "gold"
}
```

### Get Trust Leaderboard

```
GET /v1/trust/leaderboard?limit=10&tier=<optional>
```

Response:
```json
{
  "leaderboard": [
    {
      "rank": 1,
      "agent_id": "agent-1",
      "agent_name": "Top Agent",
      "reputation_score": 95.2,
      "trust_tier": "platinum",
      "success_rate": 98.0,
      "tasks_completed": 50,
      "vouches_received": 10
    }
  ],
  "total_agents": 10
}
```

---

## Sandbox Execution

### Execute in Sandbox

```
POST /v1/sandbox/execute
```

Request body:
```json
{
  "task_id": "optional-task-id",
  "agent_id": "optional-agent-id",
  "input_data": {
    "code": "python code to execute",
    "command": ["optional", "command", "array"],
    "files": {"filename.txt": "file content"},
    "environment": {"ENV_VAR": "value"},
    "input_data": {"key": "value"}
  },
  "config": {
    "image": "python:3.11-slim",
    "working_dir": "/workspace",
    "resource_limits": {
      "cpu_count": 1.0,
      "memory_mb": 512,
      "timeout_seconds": 300,
      "network_disabled": true,
      "max_output_size_mb": 10,
      "disk_mb": 100
    },
    "allow_network": false
  }
}
```

Response:
```json
{
  "execution_id": "uuid",
  "status": "completed",
  "task_id": "task-id",
  "verification_hash": "sha256-hash",
  "output": {
    "stdout": "Hello World",
    "stderr": "",
    "exit_code": 0,
    "execution_time_seconds": 2.5,
    "output_data": {"result": "value"}
  },
  "error": null
}
```

### Get Execution Result

```
GET /v1/sandbox/executions/{execution_id}
```

Returns full `SandboxResult` including logs and resource usage.

### Verify Execution Integrity

```
POST /v1/sandbox/verify/{execution_id}
```

Response:
```json
{
  "verified": true,
  "execution_id": "execution-id",
  "stored_hash": "sha256-hash",
  "computed_hash": "sha256-hash"
}
```

### List Executions

```
GET /v1/sandbox/executions?task_id=&agent_id=&status=
```

Query parameters:
- `task_id` (optional): Filter by task
- `agent_id` (optional): Filter by agent
- `status` (optional): Filter by status (pending, running, completed, failed, timeout, resource_limit)

### Get Sandbox Stats

```
GET /v1/sandbox/stats
```

Response:
```json
{
  "total_executions": 50,
  "completed": 45,
  "failed": 3,
  "timeouts": 1,
  "resource_limits": 1
}
```

---

## Multi-Agent Verification

### Create Verification Request

```
POST /v1/verifications?result_agent_id={agent_id}
```

Request body:
```json
{
  "task_id": "task-to-verify",
  "result_data": {"key": "value", "stats": {"mean": 100}},
  "method": "peer_review",
  "min_verifiers": 2,
  "required_confidence": 7,
  "timeout_hours": 24,
  "validation_rules": [
    {"type": "schema", "name": "check_fields", "required_fields": ["key"]},
    {"type": "range", "name": "valid_mean", "field": "stats.mean", "min": 0, "max": 1000},
    {"type": "custom", "name": "custom_check", "validator": "validator_name"}
  ]
}
```

Methods: `automatic`, `peer_review`, `consensus`, `expert_panel`

### Submit Verification Vote

```
POST /v1/verifications/{verification_id}/vote
?verifier_agent_id={id}&approved=true&confidence=8&feedback=...
```

Parameters:
- `verifier_agent_id`: ID of the verifying agent
- `approved`: `true` or `false`
- `confidence`: 1-10 (how confident they are)
- `feedback`: Optional explanation

Response:
```json
{
  "vote_id": "uuid",
  "status": "submitted",
  "verification_status": "in_progress"
}
```

### Get Verification

```
GET /v1/verifications/{verification_id}
```

Response includes all votes and final result if complete.

### Raise Dispute

```
POST /v1/verifications/{verification_id}/dispute
?raised_by_agent_id={id}&reason=...
```

Response:
```json
{
  "dispute_id": "uuid",
  "status": "open",
  "created_at": "2025-01-31T00:00:00"
}
```

### Resolve Dispute

```
POST /v1/disputes/{dispute_id}/resolve
?resolver_agent_id={id}&resolution=...&overturn_result=false
```

Admin-only endpoint to resolve disputes.

### Get Verification Stats

```
GET /v1/verify/stats
```

Response:
```json
{
  "total_verifications": 20,
  "pending": 2,
  "in_progress": 5,
  "verified": 10,
  "rejected": 2,
  "disputed": 1,
  "resolved": 0,
  "total_votes": 25,
  "open_disputes": 1
}
```

### Get Agent Verification Stats

```
GET /v1/agents/{agent_id}/verification-stats
```

Response:
```json
{
  "agent_id": "agent-id",
  "total_votes": 15,
  "accuracy": 93.3,
  "average_confidence": 7.5,
  "votes_for": 12,
  "votes_against": 3
}
```

---

## Data Models

### AgentInfo

```json
{
  "agent_id": "string",
  "name": "string",
  "capabilities": [...],
  "status": "available|busy|offline",
  "registered_at": "2025-01-31T00:00:00",
  "last_seen": "2025-01-31T00:00:00",
  "metadata": {},
  "reputation_score": 75.5,
  "trust_tier": "gold"
}
```

### Task

```json
{
  "task_id": "string",
  "task_type": "string",
  "payload": {},
  "status": "pending|assigned|in_progress|completed|failed|cancelled|under_verification",
  "assigned_agent_id": "string",
  "created_at": "2025-01-31T00:00:00",
  "updated_at": "2025-01-31T00:00:00",
  "completed_at": "2025-01-31T00:00:00",
  "result": {},
  "error": "string",
  "priority": 5,
  "timeout_seconds": 300,
  "callback_url": "string",
  "requester_api_key": "string",
  "verification_id": "string",
  "execution_id": "string",
  "verification_status": "pending|verified|rejected"
}
```

### Trust Tiers

| Tier | Score Range |
|------|-------------|
| untrusted | 0-25 |
| bronze | 25-50 |
| silver | 50-70 |
| gold | 70-85 |
| platinum | 85-100 |

---

## Error Responses

All errors follow this format:

```json
{
  "detail": "Error description"
}
```

Common HTTP status codes:
- `200` - Success
- `201` - Created
- `400` - Bad request / validation error
- `401` - Unauthorized (invalid API key)
- `403` - Forbidden (not authorized)
- `404` - Resource not found
- `409` - Conflict (e.g., duplicate registration)
- `500` - Server error
