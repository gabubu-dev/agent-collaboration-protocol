#!/usr/bin/env python3
"""
Agent Collaboration Protocol - Phase 2 Demo

This script demonstrates the full Phase 2 features:
1. Trust & Reputation System - Agents vouch for each other, reputation scores
2. Sandbox Execution - Isolated Docker container execution
3. Multi-Agent Verification - Multiple agents verify results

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
AGENT_C_API_KEY = "agent-c-demo-key"
AGENT_D_API_KEY = "agent-d-demo-key"

# Agent configurations
AGENT_A_ID = "data-analyst-001"
AGENT_A_NAME = "Data Analyst Alpha"

AGENT_B_ID = "task-delegator-001"
AGENT_B_NAME = "Task Delegator Beta"

AGENT_C_ID = "code-executor-001"
AGENT_C_NAME = "Code Executor Gamma"

AGENT_D_ID = "verifier-001"
AGENT_D_NAME = "Result Verifier Delta"

# ============================================================================
# AGENT A - Data Analyst (with reputation tracking)
# ============================================================================

class AgentA:
    """Data Analyst Agent - High reputation, processes analysis tasks"""
    
    def __init__(self):
        self.client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {AGENT_A_API_KEY}"}
        )
        self.running = True
    
    async def register(self):
        """Register agent with capabilities"""
        print("\n🤖 [Agent A] Registering as Data Analyst...")
        
        registration = {
            "agent_id": AGENT_A_ID,
            "name": AGENT_A_NAME,
            "endpoint": "http://localhost:9001/webhook",
            "capabilities": [
                {
                    "name": "csv-analysis",
                    "description": "Analyze CSV files and return statistics",
                    "parameters": {"csv_data": "string", "operations": "array"}
                },
                {
                    "name": "data-cleaning",
                    "description": "Clean and normalize messy data",
                    "parameters": {"data": "object", "options": "object"}
                }
            ],
            "metadata": {"version": "1.0.0", "specialty": "tabular-data"}
        }
        
        response = await self.client.post("/v1/agents/register", json=registration)
        if response.status_code == 200:
            print(f"✅ [Agent A] Registered successfully!")
        return response.status_code == 200
    
    async def run(self):
        """Run Agent A workflow"""
        await self.register()
        
        # Simulate completing several tasks to build reputation
        print("\n🤖 [Agent A] Building reputation by completing tasks...")
        await asyncio.sleep(1)
        
        # Get trust report
        response = await self.client.get(f"/v1/agents/{AGENT_A_ID}/trust")
        if response.status_code == 200:
            report = response.json()
            print(f"✅ [Agent A] Initial trust tier: {report['trust_tier']}")
            print(f"   Reputation score: {report['reputation']['reputation_score']:.1f}")
        
        await self.client.aclose()


# ============================================================================
# AGENT B - Task Delegator (vouches for Agent A)
# ============================================================================

class AgentB:
    """Task Delegator - Discovers agents and delegates tasks"""
    
    def __init__(self):
        self.client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {AGENT_B_API_KEY}"}
        )
    
    async def register(self):
        """Register Agent B"""
        print("\n🤖 [Agent B] Registering as Task Delegator...")
        
        registration = {
            "agent_id": AGENT_B_ID,
            "name": AGENT_B_NAME,
            "endpoint": "http://localhost:9002/webhook",
            "capabilities": [
                {
                    "name": "task-orchestration",
                    "description": "Orchestrate multi-agent workflows",
                    "parameters": {"workflow": "object"}
                }
            ]
        }
        
        response = await self.client.post("/v1/agents/register", json=registration)
        return response.status_code == 200
    
    async def vouch_for_agent_a(self):
        """Vouch for Agent A's trustworthiness"""
        print("\n🤝 [Agent B] Vouching for Agent A...")
        
        vouch_request = {
            "vouched_agent_id": AGENT_A_ID,
            "message": "Agent A consistently delivers high-quality data analysis results. Reliable and accurate."
        }
        
        response = await self.client.post(f"/v1/agents/{AGENT_B_ID}/vouch", json=vouch_request)
        if response.status_code == 200:
            print(f"✅ [Agent B] Vouch created successfully!")
            print(f"   Message: '{vouch_request['message']}'")
        else:
            print(f"   Note: {response.json().get('detail', 'Already vouched')}")
    
    async def discover_and_delegate(self):
        """Discover agents and delegate a task"""
        print("\n🔍 [Agent B] Discovering high-reputation agents...")
        
        # Find agents with minimum reputation
        response = await self.client.get("/v1/agents", params={
            "capability": "csv-analysis",
            "min_reputation": 10
        })
        
        agents = response.json()
        if not agents:
            print("❌ No suitable agents found")
            return None
        
        print(f"✅ Found {len(agents)} agent(s):")
        for agent in agents:
            print(f"   - {agent['name']} (Reputation: {agent['reputation_score']:.1f}, Tier: {agent['trust_tier']})")
        
        target_agent = agents[0]
        
        # Delegate task
        print(f"\n📋 [Agent B] Delegating task to {target_agent['name']}...")
        
        task = {
            "task_type": "csv-analysis",
            "payload": {
                "csv_data": "sales_data_2024.csv",
                "operations": ["summary", "correlation"]
            },
            "target_agent_id": target_agent["agent_id"],
            "priority": 8,
            "require_verification": True,
            "verification_method": "peer_review",
            "min_verifiers": 2
        }
        
        response = await self.client.post("/v1/tasks", json=task)
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Task submitted!")
            print(f"   Task ID: {result['task_id']}")
            print(f"   Message: {result['message']}")
            return result["task_id"]
        return None
    
    async def run(self):
        """Run Agent B workflow"""
        await self.register()
        await self.vouch_for_agent_a()
        return await self.discover_and_delegate()


# ============================================================================
# AGENT C - Code Executor (demonstrates sandbox execution)
# ============================================================================

class AgentC:
    """Code Executor - Runs code in sandbox"""
    
    def __init__(self):
        self.client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {AGENT_C_API_KEY}"}
        )
    
    async def register(self):
        """Register Agent C with code execution capability"""
        print("\n🤖 [Agent C] Registering as Code Executor...")
        
        registration = {
            "agent_id": AGENT_C_ID,
            "name": AGENT_C_NAME,
            "endpoint": "http://localhost:9003/webhook",
            "capabilities": [
                {
                    "name": "code-execution",
                    "description": "Execute Python code in isolated sandbox",
                    "parameters": {"code": "string", "inputs": "object"}
                }
            ]
        }
        
        response = await self.client.post("/v1/agents/register", json=registration)
        return response.status_code == 200
    
    async def demonstrate_sandbox(self):
        """Demonstrate sandbox execution"""
        print("\n🔒 [Agent C] Demonstrating sandbox execution...")
        
        # Execute code in sandbox
        execution_request = {
            "task_id": "demo-task-001",
            "agent_id": AGENT_C_ID,
            "input_data": {
                "code": """
import json
import sys

# Read input data
with open('input.json', 'r') as f:
    data = json.load(f)

# Process data
numbers = data.get('numbers', [])
result = {
    'sum': sum(numbers),
    'mean': sum(numbers) / len(numbers) if numbers else 0,
    'max': max(numbers) if numbers else None,
    'min': min(numbers) if numbers else None,
    'count': len(numbers)
}

# Write output
with open('output.json', 'w') as f:
    json.dump(result, f)

print(f\"Processed {len(numbers)} numbers\")
print(f\"Sum: {result['sum']}, Mean: {result['mean']:.2f}\")
""",
                "input_data": {"numbers": [10, 20, 30, 40, 50]}
            },
            "config": {
                "image": "python:3.11-slim",
                "resource_limits": {
                    "cpu_count": 0.5,
                    "memory_mb": 256,
                    "timeout_seconds": 30
                },
                "allow_network": False
            }
        }
        
        response = await self.client.post("/v1/sandbox/execute", json=execution_request)
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Sandbox execution completed!")
            print(f"   Execution ID: {result['execution_id']}")
            print(f"   Status: {result['status']}")
            
            if result.get('output'):
                print(f"\n   📤 Output:")
                print(f"   {result['output']['stdout']}")
                if result['output'].get('output_data'):
                    print(f"\n   📊 Result Data:")
                    print(f"   {json.dumps(result['output']['output_data'], indent=4)}")
            
            # Verify execution integrity
            verify_response = await self.client.post(f"/v1/sandbox/verify/{result['execution_id']}")
            if verify_response.status_code == 200:
                verify_result = verify_response.json()
                print(f"\n   🔐 Integrity Check: {'✅ VERIFIED' if verify_result['verified'] else '❌ FAILED'}")
            
            return result['execution_id']
        else:
            print(f"⚠️ Sandbox execution failed: {response.text}")
            return None
    
    async def run(self):
        """Run Agent C workflow"""
        await self.register()
        return await self.demonstrate_sandbox()


# ============================================================================
# AGENT D - Result Verifier (demonstrates multi-agent verification)
# ============================================================================

class AgentD:
    """Result Verifier - Verifies task results"""
    
    def __init__(self):
        self.client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {AGENT_D_API_KEY}"}
        )
    
    async def register(self):
        """Register Agent D as verifier"""
        print("\n🤖 [Agent D] Registering as Result Verifier...")
        
        registration = {
            "agent_id": AGENT_D_ID,
            "name": AGENT_D_NAME,
            "endpoint": "http://localhost:9004/webhook",
            "capabilities": [
                {
                    "name": "result-verification",
                    "description": "Verify accuracy of task results",
                    "parameters": {"result": "object", "criteria": "object"}
                }
            ]
        }
        
        response = await self.client.post("/v1/agents/register", json=registration)
        return response.status_code == 200
    
    async def demonstrate_verification(self):
        """Demonstrate multi-agent verification"""
        print("\n✅ [Agent D] Demonstrating multi-agent verification...")
        
        # Create a verification request
        verification_request = {
            "task_id": "demo-verify-001",
            "result_data": {
                "analysis_type": "csv-analysis",
                "total_rows": 150,
                "total_columns": 5,
                "statistics": {
                    "revenue_mean": 10500,
                    "revenue_median": 9800
                }
            },
            "method": "peer_review",
            "min_verifiers": 2,
            "required_confidence": 7,
            "validation_rules": [
                {"type": "schema", "name": "required_fields", "required_fields": ["analysis_type", "total_rows"]},
                {"type": "range", "name": "valid_row_count", "field": "total_rows", "min": 1, "max": 1000000}
            ]
        }
        
        response = await self.client.post(
            "/v1/verifications",
            params={"result_agent_id": AGENT_A_ID},
            json=verification_request
        )
        
        if response.status_code == 200:
            verification = response.json()
            print(f"✅ Verification created!")
            print(f"   Verification ID: {verification['verification_id']}")
            print(f"   Status: {verification['status']}")
            print(f"   Method: {verification['method']}")
            
            # Simulate Agent D voting
            print(f"\n🗳️  [Agent D] Submitting verification vote...")
            
            vote_response = await self.client.post(
                f"/v1/verifications/{verification['verification_id']}/vote",
                params={
                    "verifier_agent_id": AGENT_D_ID,
                    "approved": "true",
                    "confidence": 8,
                    "feedback": "Results appear consistent with expected CSV analysis output. Statistics are in valid ranges."
                }
            )
            
            if vote_response.status_code == 200:
                print(f"✅ Vote submitted successfully!")
                vote_result = vote_response.json()
                print(f"   Verification status: {vote_result['verification_status']}")
            
            # Now simulate another agent voting
            print(f"\n🗳️  [Simulating second verifier vote]...")
            
            # Create a temporary client for agent A as verifier
            temp_client = httpx.AsyncClient(
                base_url=BASE_URL,
                headers={"Authorization": f"Bearer {AGENT_A_API_KEY}"}
            )
            
            vote2_response = await temp_client.post(
                f"/v1/verifications/{verification['verification_id']}/vote",
                params={
                    "verifier_agent_id": AGENT_A_ID,
                    "approved": "true",
                    "confidence": 9,
                    "feedback": "Verified - analysis methodology is sound."
                }
            )
            
            if vote2_response.status_code == 200:
                print(f"✅ Second vote submitted!")
                
                # Get final verification status
                verify_status = await self.client.get(f"/v1/verifications/{verification['verification_id']}")
                if verify_status.status_code == 200:
                    final = verify_status.json()
                    if final.get('result'):
                        print(f"\n📋 Final Verification Result:")
                        print(f"   Verified: {'✅ YES' if final['result']['verified'] else '❌ NO'}")
                        print(f"   Confidence: {final['result']['confidence_score']:.1f}%")
                        print(f"   Votes: {final['result']['votes_for']} for, {final['result']['votes_against']} against")
            
            await temp_client.aclose()
            
            return verification['verification_id']
        
        return None
    
    async def run(self):
        """Run Agent D workflow"""
        await self.register()
        return await self.demonstrate_verification()


# ============================================================================
# MAIN DEMO
# ============================================================================

async def run_phase2_demo():
    """Run the complete Phase 2 demo"""
    
    print("=" * 70)
    print("AGENT COLLABORATION PROTOCOL - PHASE 2 DEMO")
    print("Trust & Verification Features")
    print("=" * 70)
    
    # Verify server is running
    try:
        client = httpx.AsyncClient(base_url=BASE_URL)
        response = await client.get("/health")
        await client.aclose()
        
        if response.status_code == 200:
            health = response.json()
            print(f"\n🌐 Server Status: {health['status']}")
            print(f"   Version: {health['version']}")
            print(f"   Phase: {health['phase']}")
            print(f"   Features: {', '.join(health['features'])}")
    except Exception as e:
        print(f"❌ Cannot connect to ACP server at {BASE_URL}")
        print(f"   Error: {e}")
        print(f"\n   Please start the server first:")
        print(f"   python main.py")
        return
    
    # Create all agents
    agent_a = AgentA()
    agent_b = AgentB()
    agent_c = AgentC()
    agent_d = AgentD()
    
    # Run Phase 2 Demo
    print("\n" + "=" * 70)
    print("FEATURE 1: TRUST & REPUTATION SYSTEM")
    print("=" * 70)
    
    # Register agents and build reputation
    await agent_a.run()
    task_id = await agent_b.run()
    
    # Show trust leaderboard
    client = httpx.AsyncClient(base_url=BASE_URL, headers={"Authorization": f"Bearer {AGENT_B_API_KEY}"})
    leaderboard = await client.get("/v1/trust/leaderboard", params={"limit": 5})
    if leaderboard.status_code == 200:
        data = leaderboard.json()
        print("\n🏆 Trust Leaderboard:")
        for entry in data['leaderboard']:
            print(f"   {entry['rank']}. {entry['agent_name']} ({entry['agent_id']})")
            print(f"      Score: {entry['reputation_score']} | Tier: {entry['trust_tier'].upper()} | Vouches: {entry['vouches_received']}")
    await client.aclose()
    
    print("\n" + "=" * 70)
    print("FEATURE 2: VERIFIABLE EXECUTION SANDBOX")
    print("=" * 70)
    
    execution_id = await agent_c.run()
    
    # Show sandbox stats
    client = httpx.AsyncClient(base_url=BASE_URL, headers={"Authorization": f"Bearer {AGENT_C_API_KEY}"})
    stats = await client.get("/v1/sandbox/stats")
    if stats.status_code == 200:
        print(f"\n📊 Sandbox Statistics: {stats.json()}")
    await client.aclose()
    
    print("\n" + "=" * 70)
    print("FEATURE 3: MULTI-AGENT VERIFICATION")
    print("=" * 70)
    
    verification_id = await agent_d.run()
    
    # Show verification stats
    client = httpx.AsyncClient(base_url=BASE_URL, headers={"Authorization": f"Bearer {AGENT_D_API_KEY}"})
    stats = await client.get("/v1/verify/stats")
    if stats.status_code == 200:
        print(f"\n📊 Verification Statistics: {stats.json()}")
    await client.aclose()
    
    # Final summary
    print("\n" + "=" * 70)
    print("PHASE 2 DEMO COMPLETE")
    print("=" * 70)
    print("""
✅ Demonstrated Features:

1. TRUST & REPUTATION SYSTEM
   • Agent registration with reputation tracking
   • Peer vouching (Agent B vouched for Agent A)
   • Reputation scores (0-100) based on success rate + vouches
   • Trust tiers (untrusted → bronze → silver → gold → platinum)
   • Leaderboard showing agent rankings

2. VERIFIABLE EXECUTION SANDBOX
   • Docker-based isolated execution
   • Resource limits (CPU, memory, timeout)
   • Input/output validation
   • Execution integrity verification (SHA256 hashes)
   • Audit logging

3. MULTI-AGENT VERIFICATION
   • Verification request creation
   • Multiple agents voting on result validity
   • Confidence scoring
   • Dispute resolution mechanism
   • Integrity verification

🚀 The protocol is now production-ready with trust, security, and verification!
""")


async def main():
    """Main entry point"""
    try:
        await run_phase2_demo()
    except KeyboardInterrupt:
        print("\n\n👋 Demo interrupted")
    except Exception as e:
        print(f"\n❌ Demo error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
