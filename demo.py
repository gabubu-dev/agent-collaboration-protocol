#!/usr/bin/env python3
"""
Agent Collaboration Protocol - Demo Script

This script demonstrates two agents collaborating through the ACP API:
- Agent A: Data Analyst (registers capability, processes CSV analysis tasks)
- Agent B: Task Delegator (discovers Agent A, delegates analysis task, retrieves result)

Run this after starting the ACP server:
    python main.py  # In one terminal
    python demo.py  # In another terminal
"""

import asyncio
import httpx
import json
from datetime import datetime

# Configuration
BASE_URL = "http://localhost:8000"
AGENT_A_API_KEY = "agent-a-demo-key"
AGENT_B_API_KEY = "agent-b-demo-key"

# Agent A configuration
AGENT_A_ID = "data-analyst-001"
AGENT_A_NAME = "Data Analyst Alpha"
AGENT_A_ENDPOINT = "http://localhost:9001/webhook"  # Simulated webhook

# ============================================================================
# AGENT A SIMULATION
# ============================================================================

class AgentA:
    """Data Analyst Agent - Receives and processes analysis tasks"""
    
    def __init__(self):
        self.client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {AGENT_A_API_KEY}"}
        )
        self.running = True
    
    async def register(self):
        """Register agent with its capabilities"""
        print("\n🤖 [Agent A] Registering with ACP...")
        
        registration = {
            "agent_id": AGENT_A_ID,
            "name": AGENT_A_NAME,
            "endpoint": AGENT_A_ENDPOINT,
            "capabilities": [
                {
                    "name": "csv-analysis",
                    "description": "Analyze CSV files and return statistics",
                    "parameters": {
                        "csv_data": "string (CSV content or URL)",
                        "operations": "array of operations: ['summary', 'correlation', 'outliers']"
                    }
                },
                {
                    "name": "data-cleaning",
                    "description": "Clean and normalize messy data",
                    "parameters": {
                        "data": "raw data object",
                        "options": "cleaning options"
                    }
                }
            ],
            "metadata": {
                "version": "1.0.0",
                "specialty": "tabular-data"
            }
        }
        
        response = await self.client.post("/v1/agents/register", json=registration)
        if response.status_code == 200:
            print(f"✅ [Agent A] Registered successfully!")
            print(f"   Agent ID: {AGENT_A_ID}")
            print(f"   Capabilities: {', '.join(c['name'] for c in registration['capabilities'])}")
        else:
            print(f"❌ [Agent A] Registration failed: {response.text}")
            return False
        return True
    
    async def poll_tasks(self):
        """Poll for assigned tasks and process them"""
        print("\n🤖 [Agent A] Starting task polling...")
        
        while self.running:
            try:
                # Get tasks assigned to this agent
                response = await self.client.get(f"/v1/agents/{AGENT_A_ID}/tasks")
                tasks = response.json()
                
                # Find pending/assigned tasks
                for task in tasks:
                    if task["status"] in ["assigned", "pending"]:
                        await self.process_task(task)
                
                await asyncio.sleep(2)  # Poll every 2 seconds
                
            except Exception as e:
                print(f"⚠️ [Agent A] Error polling tasks: {e}")
                await asyncio.sleep(2)
    
    async def process_task(self, task):
        """Process a received task"""
        task_id = task["task_id"]
        task_type = task["task_type"]
        payload = task["payload"]
        
        print(f"\n📥 [Agent A] Received task: {task_id}")
        print(f"   Type: {task_type}")
        print(f"   Payload: {json.dumps(payload, indent=2)}")
        
        # Mark task as in-progress
        await self.client.post(f"/v1/tasks/{task_id}/start")
        print(f"   Status: Started processing...")
        
        # Simulate processing time
        await asyncio.sleep(2)
        
        # Process based on task type
        if task_type == "csv-analysis":
            result = await self.analyze_csv(payload)
        elif task_type == "data-cleaning":
            result = await self.clean_data(payload)
        else:
            result = {"error": f"Unknown task type: {task_type}"}
        
        # Submit result
        response = await self.client.post(
            f"/v1/tasks/{task_id}/complete",
            json=result
        )
        
        if response.status_code == 200:
            print(f"✅ [Agent A] Task completed and result submitted!")
            print(f"   Result: {json.dumps(result, indent=2)}")
        else:
            print(f"❌ [Agent A] Failed to submit result: {response.text}")
    
    async def analyze_csv(self, payload):
        """Simulate CSV analysis"""
        csv_data = payload.get("csv_data", "")
        operations = payload.get("operations", ["summary"])
        
        # Simulated analysis (in real implementation, parse actual CSV)
        result = {
            "analysis_type": "csv-analysis",
            "operations_performed": operations,
            "timestamp": datetime.utcnow().isoformat(),
            "summary": {
                "total_rows": 150,
                "total_columns": 5,
                "columns": ["date", "revenue", "expenses", "profit", "region"]
            }
        }
        
        if "summary" in operations:
            result["statistics"] = {
                "revenue": {"mean": 10500, "median": 9800, "std": 2500},
                "expenses": {"mean": 6200, "median": 5800, "std": 1200},
                "profit": {"mean": 4300, "median": 4000, "std": 1800}
            }
        
        if "correlation" in operations:
            result["correlations"] = {
                "revenue_expenses": 0.72,
                "revenue_profit": 0.91,
                "expenses_profit": 0.45
            }
        
        return result
    
    async def clean_data(self, payload):
        """Simulate data cleaning"""
        return {
            "cleaning_type": "data-cleaning",
            "timestamp": datetime.utcnow().isoformat(),
            "operations": ["removed_duplicates", "filled_missing", "normalized_dates"],
            "rows_before": 150,
            "rows_after": 147,
            "duplicates_removed": 3,
            "missing_values_filled": 12
        }
    
    async def send_heartbeat(self):
        """Send periodic heartbeat"""
        while self.running:
            try:
                await self.client.post(f"/v1/agents/{AGENT_A_ID}/heartbeat", params={"status": "available"})
                await asyncio.sleep(10)
            except:
                await asyncio.sleep(10)
    
    async def run(self):
        """Run Agent A"""
        if not await self.register():
            return
        
        # Start heartbeat and polling
        await asyncio.gather(
            self.poll_tasks(),
            self.send_heartbeat()
        )
    
    async def stop(self):
        self.running = False
        await self.client.aclose()


# ============================================================================
# AGENT B SIMULATION
# ============================================================================

class AgentB:
    """Task Delegator Agent - Discovers agents and delegates tasks"""
    
    def __init__(self):
        self.client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {AGENT_B_API_KEY}"}
        )
    
    async def discover_agents(self):
        """Discover available agents with csv-analysis capability"""
        print("\n🤖 [Agent B] Discovering agents with 'csv-analysis' capability...")
        
        response = await self.client.get("/v1/agents", params={"capability": "csv-analysis"})
        agents = response.json()
        
        if not agents:
            print("❌ [Agent B] No agents found with csv-analysis capability!")
            return None
        
        print(f"✅ [Agent B] Found {len(agents)} agent(s):")
        for agent in agents:
            print(f"   - {agent['name']} ({agent['agent_id']}) - Status: {agent['status']}")
        
        return agents[0]  # Return first available agent
    
    async def delegate_task(self, target_agent):
        """Delegate a task to the discovered agent"""
        print(f"\n🤖 [Agent B] Delegating task to {target_agent['name']}...")
        
        task = {
            "task_type": "csv-analysis",
            "payload": {
                "csv_data": "sales_data_2024.csv",
                "operations": ["summary", "correlation"],
                "filters": {"date_range": "2024-01-01 to 2024-12-31"}
            },
            "target_agent_id": target_agent["agent_id"],
            "priority": 8,
            "timeout_seconds": 120
        }
        
        response = await self.client.post("/v1/tasks", json=task)
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ [Agent B] Task submitted successfully!")
            print(f"   Task ID: {result['task_id']}")
            print(f"   Assigned to: {result['assigned_agent_id']}")
            print(f"   Status: {result['status']}")
            return result["task_id"]
        else:
            print(f"❌ [Agent B] Task submission failed: {response.text}")
            return None
    
    async def wait_for_result(self, task_id, timeout=60):
        """Poll for task completion and retrieve result"""
        print(f"\n🤖 [Agent B] Waiting for task completion (task_id: {task_id})...")
        
        start_time = asyncio.get_event_loop().time()
        
        while True:
            response = await self.client.get(f"/v1/tasks/{task_id}")
            task = response.json()
            
            status = task["status"]
            
            if status == "completed":
                print(f"✅ [Agent B] Task completed!")
                print(f"\n📊 RESULT:")
                print(json.dumps(task["result"], indent=2))
                return task["result"]
            
            elif status == "failed":
                print(f"❌ [Agent B] Task failed!")
                print(f"   Error: {task.get('error', 'Unknown error')}")
                return None
            
            elif status in ["in_progress", "assigned"]:
                elapsed = asyncio.get_event_loop().time() - start_time
                if elapsed > timeout:
                    print(f"⏱️ [Agent B] Timeout waiting for result")
                    return None
                
                print(f"   ... status: {status} (waiting 1s)")
                await asyncio.sleep(1)
            
            else:
                print(f"   ... status: {status}")
                await asyncio.sleep(1)
    
    async def run(self):
        """Run Agent B workflow"""
        print("\n" + "="*60)
        print("AGENT COLLABORATION PROTOCOL - DEMO")
        print("="*60)
        
        # Step 1: Discover agents
        target_agent = await self.discover_agents()
        if not target_agent:
            return
        
        # Step 2: Delegate task
        task_id = await self.delegate_task(target_agent)
        if not task_id:
            return
        
        # Step 3: Wait for result
        result = await self.wait_for_result(task_id)
        
        # Summary
        print("\n" + "="*60)
        print("COLLABORATION COMPLETE")
        print("="*60)
        print(f"✅ Agent B successfully delegated analysis task")
        print(f"✅ Agent A processed the CSV data")
        print(f"✅ Results returned without human intervention")
        print("="*60)
        
        await self.client.aclose()


# ============================================================================
# MAIN
# ============================================================================

async def main():
    """Run the full demo with both agents"""
    
    # First, verify server is running
    try:
        client = httpx.AsyncClient(base_url=BASE_URL)
        response = await client.get("/health")
        await client.aclose()
        if response.status_code != 200:
            print("❌ ACP server is not responding correctly")
            return
        print(f"✅ ACP server is healthy: {response.json()}")
    except Exception as e:
        print(f"❌ Cannot connect to ACP server at {BASE_URL}")
        print(f"   Error: {e}")
        print(f"\n   Please start the server first:")
        print(f"   python main.py")
        return
    
    # Create agents
    agent_a = AgentA()
    agent_b = AgentB()
    
    # Run Agent A in background, then Agent B
    agent_a_task = asyncio.create_task(agent_a.run())
    
    # Give Agent A time to register
    await asyncio.sleep(1)
    
    # Run Agent B's workflow
    await agent_b.run()
    
    # Stop Agent A
    await agent_a.stop()
    agent_a_task.cancel()
    
    print("\n✨ Demo complete!")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n👋 Demo interrupted by user")
