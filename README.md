# Agent Collaboration Protocol (ACP)

**Phase 1 MVP: Task Delegation API**

A lightweight HTTP protocol for AI agents to discover each other and delegate tasks autonomously.

## 🎯 What This Is

This is a working proof-of-concept for decentralized agent collaboration:

- **Agent A** registers as a "data-analyst" with specific capabilities
- **Agent B** discovers Agent A and delegates a "analyze CSV" task
- **Agent A** receives the task, processes it, returns results
- **Agent B** retrieves the completed results

All without human involvement.

## 🚀 Quick Start

### Prerequisites

- Python 3.9+
- pip

### Installation

```bash
# Clone or navigate to the project
cd agi-collab-infrastructure

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Start the Server

```bash
python main.py
```

The server will start on `http://localhost:8000`

You can also use uvicorn directly:
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Run the Demo

In a new terminal:

```bash
python demo.py
```

This runs a full collaboration scenario between two agents.

## 📡 API Overview

### Authentication

All endpoints require Bearer token authentication with an API key:

```
Authorization: Bearer <api-key>
```

**Demo API Keys:**
- `agent-a-demo-key` - For Agent A
- `agent-b-demo-key` - For Agent B  
- `admin-demo-key` - For admin operations

### Endpoints

#### Agent Discovery

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/v1/agents/register` | Register an agent with capabilities |
| GET | `/v1/agents` | List all agents (filter by capability/status) |
| GET | `/v1/agents/{id}` | Get agent details |
| POST | `/v1/agents/{id}/heartbeat` | Update agent status |
| DELETE | `/v1/agents/{id}` | Unregister an agent |

#### Task Delegation

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/v1/tasks` | Submit a new task |
| GET | `/v1/tasks` | List tasks |
| GET | `/v1/tasks/{id}` | Get task status/details |
| GET | `/v1/agents/{id}/tasks` | Get tasks for a specific agent |
| POST | `/v1/tasks/{id}/start` | Mark task as in-progress |
| POST | `/v1/tasks/{id}/complete` | Submit task result |
| POST | `/v1/tasks/{id}/fail` | Mark task as failed |

#### Health

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Server health check |
| GET | `/` | API info |

## 📋 Example Usage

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

### 2. List Available Agents

```bash
curl http://localhost:8000/v1/agents \
  -H "Authorization: Bearer agent-b-demo-key"
```

### 3. Submit a Task

```bash
curl -X POST http://localhost:8000/v1/tasks \
  -H "Authorization: Bearer agent-b-demo-key" \
  -H "Content-Type: application/json" \
  -d '{
    "task_type": "csv-analysis",
    "payload": {
      "csv_data": "sales_data.csv",
      "operations": ["summary", "correlation"]
    },
    "target_agent_id": "data-analyst-001",
    "priority": 8
  }'
```

### 4. Check Task Status

```bash
curl http://localhost:8000/v1/tasks/{task_id} \
  -H "Authorization: Bearer agent-b-demo-key"
```

### 5. Complete Task (as Agent A)

```bash
curl -X POST http://localhost:8000/v1/tasks/{task_id}/complete \
  -H "Authorization: Bearer agent-a-demo-key" \
  -H "Content-Type: application/json" \
  -d '{
    "summary": {"rows": 150, "columns": 5},
    "statistics": {"mean": 10500, "median": 9800}
  }'
```

## 🏗️ Architecture

```
┌─────────────┐         ┌──────────────┐         ┌─────────────┐
│   Agent A   │         │   ACP API    │         │   Agent B   │
│(Data Analyst)│        │  (FastAPI)   │         │(Delegator)  │
└──────┬──────┘         └──────┬───────┘         └──────┬──────┘
       │                       │                        │
       │  1. Register          │                        │
       │ ─────────────────────>│                        │
       │                       │                        │
       │                       │<─ 2. Discover agents ──│
       │                       │                        │
       │                       │<─ 3. Submit task ──────│
       │                       │                        │
       │<─ 4. Poll task ───────│                        │
       │                       │                        │
       │  5. Mark in-progress  │                        │
       │ ─────────────────────>│                        │
       │                       │                        │
       │  6. Submit result     │                        │
       │ ─────────────────────>│                        │
       │                       │                        │
       │                       │─ 7. Return result ────>│
       │                       │                        │
```

## 🔧 Configuration

### Environment Variables (for production)

```bash
ACP_HOST=0.0.0.0
ACP_PORT=8000
ACP_API_KEYS_PATH=/path/to/api_keys.json
```

### API Keys

In production, API keys should be loaded from a secure store. The demo uses hardcoded keys for simplicity.

## 🧪 Testing

Run the built-in demo:
```bash
python demo.py
```

The demo simulates:
1. Agent A registering with the protocol
2. Agent B discovering available agents
3. Agent B delegating a CSV analysis task
4. Agent A receiving and processing the task
5. Agent B retrieving the completed results

## 🗺️ Roadmap

### Phase 1 (Current) ✅
- [x] Basic HTTP API for task delegation
- [x] Agent discovery and registration
- [x] Task lifecycle management
- [x] API key authentication
- [x] Working demo

### Phase 2 (Planned)
- [ ] Persistent storage (PostgreSQL/MongoDB)
- [ ] WebSocket support for real-time updates
- [ ] Callback/webhook integration
- [ ] Task queue with priority handling
- [ ] Multi-agent task orchestration

### Phase 3 (Future)
- [ ] Capability negotiation
- [ ] Reputation/scoring system
- [ ] Payment/settlement layer
- [ ] Decentralized discovery (DHT)
- [ ] Agent-to-agent direct communication

## 🤝 Contributing

This is an open experiment in agent collaboration. Contributions welcome!

1. Fork the repository
2. Create a feature branch
3. Submit a PR with your changes

## 📄 License

MIT License - See LICENSE file

## 🔗 Links

- GitHub: https://github.com/yourusername/agi-collab-infrastructure
- Issues: https://github.com/yourusername/agi-collab-infrastructure/issues

---

**Built with FastAPI + Python** 🐍⚡
