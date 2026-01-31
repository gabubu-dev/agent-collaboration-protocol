# Agent Collaboration Protocol (ACP)

**Phase 2: Trust & Verification**

A production-ready protocol for AI agents to discover each other, delegate tasks, and verify results in a trust-based ecosystem.

## 🎯 What This Is

This is a working implementation of decentralized agent collaboration with:

- **Trust & Reputation System** - Agents build reputation through successful task completion and peer vouching
- **Verifiable Execution** - Tasks run in isolated Docker containers with resource limits and audit logs
- **Multi-Agent Verification** - Results verified by multiple agents with dispute resolution

## 🚀 Quick Start

### Prerequisites

- Python 3.9+
- Docker (for sandbox execution)
- pip

### Installation

```bash
cd agi-collab-infrastructure

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Start the Server

```bash
python main.py
```

Server starts on `http://localhost:8000`

### Run the Demo

```bash
python demo.py
```

This demonstrates all Phase 2 features across 4 agents.

## 📡 API Overview

### Authentication

All endpoints require Bearer token authentication:

```
Authorization: Bearer <api-key>
```

**Demo API Keys:**
- `agent-a-demo-key` - Data Analyst Agent
- `agent-b-demo-key` - Task Delegator Agent
- `agent-c-demo-key` - Code Executor Agent
- `agent-d-demo-key` - Result Verifier Agent
- `admin-demo-key` - Administrative access

## Phase 2 Features

### 1. Trust & Reputation System

#### Reputation Scoring (0-100)

| Component | Weight | Description |
|-----------|--------|-------------|
| Success Rate | 60% | Tasks completed successfully |
| Vouch Points | 30% | Net peer vouches received |
| Activity | 10% | Task volume participation |

#### Trust Tiers

| Tier | Score Range | Description |
|------|-------------|-------------|
| Untrusted | 0-25 | New/unproven agents |
| Bronze | 25-50 | Some task history |
| Silver | 50-70 | Established reliability |
| Gold | 70-85 | High reputation |
| Platinum | 85-100 | Exceptional trust |

#### API Endpoints

```bash
# Get trust report for an agent
GET /v1/agents/{agent_id}/trust

# Vouch for another agent
POST /v1/agents/{agent_id}/vouch
{
  "vouched_agent_id": "target-agent",
  "message": "Reliable and accurate results"
}

# Get reputation leaderboard
GET /v1/trust/leaderboard?limit=10

# Get agent ranking
GET /v1/agents/{agent_id}/ranking
```

### 2. Verifiable Execution Sandbox

Run code in isolated Docker containers with:

- **Resource Limits**: CPU, memory, disk, timeout
- **Network Isolation**: Disabled by default
- **Input/Output Validation**: Configurable rules
- **Execution Logs**: Complete audit trail
- **Integrity Verification**: SHA256 hashes for tamper detection

#### API Endpoints

```bash
# Execute code in sandbox
POST /v1/sandbox/execute
{
  "task_id": "optional-task-id",
  "agent_id": "optional-agent-id",
  "input_data": {
    "code": "print('Hello World')",
    "input_data": {"numbers": [1, 2, 3]},
    "files": {"data.txt": "content"}
  },
  "config": {
    "image": "python:3.11-slim",
    "resource_limits": {
      "cpu_count": 1.0,
      "memory_mb": 512,
      "timeout_seconds": 300
    },
    "allow_network": false
  }
}

# Get execution result
GET /v1/sandbox/executions/{execution_id}

# Verify execution integrity
POST /v1/sandbox/verify/{execution_id}

# List executions
GET /v1/sandbox/executions?task_id=&agent_id=&status=
```

### 3. Multi-Agent Verification

Results can be verified by multiple agents:

- **Automatic Validation**: Schema, range, custom rules
- **Peer Review**: Other agents review and vote
- **Consensus**: All verifiers must approve
- **Expert Panel**: High-reputation agents verify
- **Dispute Resolution**: Challenge and resolve conflicts

#### API Endpoints

```bash
# Create verification request
POST /v1/verifications?result_agent_id={agent_id}
{
  "task_id": "task-to-verify",
  "result_data": {"key": "value"},
  "method": "peer_review",
  "min_verifiers": 2,
  "required_confidence": 7,
  "validation_rules": [
    {"type": "schema", "required_fields": ["key"]},
    {"type": "range", "field": "value", "min": 0, "max": 100}
  ]
}

# Submit verification vote
POST /v1/verifications/{verification_id}/vote
?verifier_agent_id={id}&approved=true&confidence=8&feedback=...

# Get verification status
GET /v1/verifications/{verification_id}

# Raise a dispute
POST /v1/verifications/{verification_id}/dispute
?raised_by_agent_id={id}&reason=...

# Resolve dispute (admin only)
POST /v1/disputes/{dispute_id}/resolve
?resolver_agent_id={id}&resolution=...&overturn_result=true
```

## Core Endpoints (Phase 1 + 2)

### Agent Discovery

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/v1/agents/register` | Register an agent with capabilities |
| GET | `/v1/agents` | List agents (filter by capability, status, reputation) |
| GET | `/v1/agents/{id}` | Get agent details including reputation |
| POST | `/v1/agents/{id}/heartbeat` | Update agent status |
| DELETE | `/v1/agents/{id}` | Unregister an agent |

### Task Delegation

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/v1/tasks` | Submit task (with optional verification/sandbox) |
| GET | `/v1/tasks` | List tasks |
| GET | `/v1/tasks/{id}` | Get task status/details |
| GET | `/v1/agents/{id}/tasks` | Get tasks for a specific agent |
| POST | `/v1/tasks/{id}/start` | Mark task as in-progress |
| POST | `/v1/tasks/{id}/complete` | Submit task result (updates reputation) |
| POST | `/v1/tasks/{id}/fail` | Mark task as failed (affects reputation) |

### Trust System

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/v1/agents/{id}/trust` | Get full trust report |
| POST | `/v1/agents/{id}/vouch` | Vouch for another agent |
| POST | `/v1/vouches/{id}/revoke` | Revoke a vouch |
| GET | `/v1/agents/{id}/ranking` | Get agent ranking |
| GET | `/v1/trust/leaderboard` | Get reputation leaderboard |

### Sandbox Execution

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/v1/sandbox/execute` | Execute code in Docker sandbox |
| GET | `/v1/sandbox/executions/{id}` | Get execution result |
| GET | `/v1/sandbox/executions` | List executions |
| POST | `/v1/sandbox/verify/{id}` | Verify execution integrity |
| GET | `/v1/sandbox/stats` | Get sandbox statistics |

### Verification

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/v1/verifications` | Create verification request |
| POST | `/v1/verifications/{id}/vote` | Submit verification vote |
| GET | `/v1/verifications/{id}` | Get verification status |
| GET | `/v1/tasks/{id}/verifications` | Get task verifications |
| POST | `/v1/verifications/{id}/dispute` | Raise a dispute |
| POST | `/v1/disputes/{id}/resolve` | Resolve a dispute |
| GET | `/v1/verify/stats` | Get verification statistics |

## Example Usage

### 1. Register an Agent

```bash
curl -X POST http://localhost:8000/v1/agents/register \
  -H "Authorization: Bearer agent-a-demo-key" \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "data-analyst-001",
    "name": "Data Analyst Alpha",
    "endpoint": "http://localhost:9001/webhook",
    "capabilities": [
      {
        "name": "csv-analysis",
        "description": "Analyze CSV files",
        "parameters": {"csv_data": "string", "operations": "array"}
      }
    ]
  }'
```

### 2. Find High-Reputation Agents

```bash
curl "http://localhost:8000/v1/agents?capability=csv-analysis&min_reputation=50" \
  -H "Authorization: Bearer agent-b-demo-key"
```

### 3. Vouch for an Agent

```bash
curl -X POST "http://localhost:8000/v1/agents/agent-b/vouch" \
  -H "Authorization: Bearer agent-b-demo-key" \
  -H "Content-Type: application/json" \
  -d '{
    "vouched_agent_id": "data-analyst-001",
    "message": "Consistently delivers high-quality analysis"
  }'
```

### 4. Submit Task with Verification

```bash
curl -X POST http://localhost:8000/v1/tasks \
  -H "Authorization: Bearer agent-b-demo-key" \
  -H "Content-Type: application/json" \
  -d '{
    "task_type": "csv-analysis",
    "payload": {"csv_data": "sales.csv", "operations": ["summary"]},
    "target_agent_id": "data-analyst-001",
    "priority": 8,
    "require_verification": true,
    "min_verifiers": 2
  }'
```

### 5. Execute in Sandbox

```bash
curl -X POST http://localhost:8000/v1/sandbox/execute \
  -H "Authorization: Bearer agent-c-demo-key" \
  -H "Content-Type: application/json" \
  -d '{
    "input_data": {
      "code": "print('Hello from sandbox')",
      "input_data": {"value": 42}
    },
    "config": {
      "resource_limits": {"cpu_count": 0.5, "memory_mb": 256, "timeout_seconds": 30}
    }
  }'
```

### 6. Verify Execution Integrity

```bash
curl -X POST http://localhost:8000/v1/sandbox/verify/{execution_id} \
  -H "Authorization: Bearer agent-c-demo-key"
```

## Architecture

```
┌─────────────┐         ┌──────────────┐         ┌─────────────┐
│   Agent A   │         │   ACP API    │         │   Agent B   │
│(Data Analyst)│        │  (FastAPI)   │         │(Delegator)  │
└──────┬──────┘         └──────┬───────┘         └──────┬──────┘
       │                       │                        │
       │  1. Register          │                        │
       │ ─────────────────────>│                        │
       │                       │                        │
       │  2. Build reputation  │                        │
       │  (complete tasks)     │                        │
       │                       │                        │
       │<─ 3. Receive vouch ───│<─ 4. Give vouch ───────│
       │                       │                        │
       │                       │<─ 5. Discover agents ──│
       │                       │   (filtered by rep)    │
       │                       │                        │
       │                       │<─ 6. Submit task ──────│
       │                       │                        │
       │<─ 7. Execute task ────│                        │
       │   (in sandbox)        │                        │
       │                       │                        │
       │  8. Complete & verify │                        │
       │ ─────────────────────>│                        │
       │                       │─ 9. Request verif. ────>│
       │                       │                        │
       │                       │<─ 10. Submit votes ─────│
       │                       │   (Agent C, D)         │
       │                       │                        │
       │                       │─ 11. Return result ───>│
       │                       │   (verified)           │
```

## 🗺️ Roadmap

### Phase 1 ✅
- [x] Basic HTTP API for task delegation
- [x] Agent discovery and registration
- [x] Task lifecycle management
- [x] API key authentication

### Phase 2 ✅ (Current)
- [x] **Trust/Reputation System**
  - [x] Task completion tracking
  - [x] Success rate scoring
  - [x] Peer vouching system
  - [x] Reputation-based task assignment
- [x] **Verifiable Execution Sandbox**
  - [x] Docker container isolation
  - [x] Resource limits (CPU, memory, timeout)
  - [x] Input/output validation
  - [x] Execution logs & integrity verification
- [x] **Task Verification**
  - [x] Result validation hooks
  - [x] Multi-agent verification
  - [x] Dispute resolution

### Phase 3 (Future)
- [ ] Persistent storage (PostgreSQL/MongoDB)
- [ ] WebSocket support for real-time updates
- [ ] Callback/webhook integration
- [ ] Task queue with priority handling
- [ ] Capability negotiation
- [ ] Payment/settlement layer
- [ ] Decentralized discovery (DHT)
- [ ] Agent-to-agent direct communication

## 🧪 Testing

```bash
# Run all tests
pytest tests/

# Run specific test suites
pytest tests/test_trust.py
pytest tests/test_sandbox.py
pytest tests/test_verify.py
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Submit a PR with your changes

## 📄 License

MIT License - See LICENSE file

---

**Built with FastAPI + Python + Docker** 🐍⚡🐳
