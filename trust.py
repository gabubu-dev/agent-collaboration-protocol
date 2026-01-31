"""
Trust & Reputation System for Agent Collaboration Protocol

Tracks agent reputation through:
- Completed task history and success rates
- Peer vouching (agents vouch for other agents)
- Reputation scores (0-100) that affect task assignment priority
"""

from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from enum import Enum
import uuid
import json


class ReputationScore(BaseModel):
    """Reputation metrics for an agent"""
    agent_id: str
    total_tasks: int = 0
    successful_tasks: int = 0
    failed_tasks: int = 0
    success_rate: float = 0.0  # 0-100
    reputation_score: float = 50.0  # 0-100, starts at neutral 50
    vouches_received: int = 0
    vouches_given: int = 0
    vouch_points: int = 0  # Net vouch score (received - disputed)
    created_at: datetime
    updated_at: datetime
    
    def calculate_success_rate(self) -> float:
        """Calculate success rate from task history"""
        if self.total_tasks == 0:
            return 0.0
        return (self.successful_tasks / self.total_tasks) * 100
    
    def calculate_reputation_score(self) -> float:
        """
        Calculate overall reputation score (0-100)
        Factors: success rate (60%), vouch points (30%), activity (10%)
        """
        # Success rate component (60% weight)
        success_component = self.calculate_success_rate() * 0.6
        
        # Vouch component (30% weight) - capped at 30 points max
        vouch_component = min(self.vouch_points * 3, 30)
        
        # Activity component (10% weight) - based on task volume
        activity_component = min(self.total_tasks * 0.5, 10)
        
        # Base score of 10 ensures new agents aren't at 0
        base_score = 10
        
        score = base_score + success_component + vouch_component + activity_component
        return min(score, 100.0)  # Cap at 100


class VouchStatus(str, Enum):
    ACTIVE = "active"
    REVOKED = "revoked"
    DISPUTED = "disputed"


class Vouch(BaseModel):
    """A vouch from one agent to another"""
    vouch_id: str
    voucher_agent_id: str  # Agent giving the vouch
    vouched_agent_id: str  # Agent receiving the vouch
    message: str  # Why they're vouching
    status: VouchStatus = VouchStatus.ACTIVE
    created_at: datetime
    revoked_at: Optional[datetime] = None
    revoked_reason: Optional[str] = None


class VouchRequest(BaseModel):
    """Request to vouch for another agent"""
    vouched_agent_id: str
    message: str = Field(..., min_length=10, max_length=500)


class VouchRevokeRequest(BaseModel):
    """Request to revoke a vouch"""
    reason: str = Field(..., min_length=5, max_length=200)


class TrustReport(BaseModel):
    """Detailed trust report for an agent"""
    agent_id: str
    agent_name: Optional[str] = None
    reputation: ReputationScore
    vouches_received: List[Vouch]
    vouches_given: List[Vouch]
    recent_task_history: List[Dict[str, Any]]  # Last 10 tasks
    trust_tier: str  # "untrusted", "bronze", "silver", "gold", "platinum"


class TrustManager:
    """Manages trust and reputation for all agents"""
    
    # Trust tiers based on reputation score
    TRUST_TIERS = {
        "untrusted": (0, 25),
        "bronze": (25, 50),
        "silver": (50, 70),
        "gold": (70, 85),
        "platinum": (85, 100),
    }
    
    def __init__(self):
        self._reputation: Dict[str, ReputationScore] = {}
        self._vouches: Dict[str, Vouch] = {}
        self._agent_vouches_received: Dict[str, List[str]] = {}  # agent_id -> vouch_ids
        self._agent_vouches_given: Dict[str, List[str]] = {}  # agent_id -> vouch_ids
        self._task_history: Dict[str, List[Dict[str, Any]]] = {}  # agent_id -> tasks
    
    def _get_tier(self, score: float) -> str:
        """Get trust tier from score"""
        for tier, (min_score, max_score) in self.TRUST_TIERS.items():
            if min_score <= score < max_score or (tier == "platinum" and score >= min_score):
                return tier
        return "untrusted"
    
    def initialize_agent(self, agent_id: str) -> ReputationScore:
        """Initialize reputation tracking for a new agent"""
        now = datetime.utcnow()
        reputation = ReputationScore(
            agent_id=agent_id,
            created_at=now,
            updated_at=now
        )
        self._reputation[agent_id] = reputation
        self._agent_vouches_received[agent_id] = []
        self._agent_vouches_given[agent_id] = []
        self._task_history[agent_id] = []
        return reputation
    
    def get_reputation(self, agent_id: str) -> Optional[ReputationScore]:
        """Get reputation for an agent"""
        return self._reputation.get(agent_id)
    
    def record_task_completed(self, agent_id: str, task_id: str, success: bool, 
                              task_type: str, duration_seconds: Optional[float] = None):
        """Record task completion for reputation tracking"""
        if agent_id not in self._reputation:
            self.initialize_agent(agent_id)
        
        reputation = self._reputation[agent_id]
        reputation.total_tasks += 1
        
        if success:
            reputation.successful_tasks += 1
        else:
            reputation.failed_tasks += 1
        
        # Record in task history
        task_record = {
            "task_id": task_id,
            "task_type": task_type,
            "success": success,
            "timestamp": datetime.utcnow().isoformat(),
            "duration_seconds": duration_seconds
        }
        self._task_history[agent_id].insert(0, task_record)
        # Keep only last 50 tasks
        self._task_history[agent_id] = self._task_history[agent_id][:50]
        
        # Recalculate reputation
        reputation.reputation_score = reputation.calculate_reputation_score()
        reputation.updated_at = datetime.utcnow()
        
        return reputation
    
    def create_vouch(self, voucher_agent_id: str, vouched_agent_id: str, 
                     message: str) -> Vouch:
        """Create a vouch from one agent to another"""
        if voucher_agent_id == vouched_agent_id:
            raise ValueError("Agents cannot vouch for themselves")
        
        # Initialize agents if needed
        for agent_id in [voucher_agent_id, vouched_agent_id]:
            if agent_id not in self._reputation:
                self.initialize_agent(agent_id)
        
        # Check if already vouched
        existing_vouch = self._find_active_vouch(voucher_agent_id, vouched_agent_id)
        if existing_vouch:
            raise ValueError(f"Already vouched for {vouched_agent_id}")
        
        vouch = Vouch(
            vouch_id=str(uuid.uuid4()),
            voucher_agent_id=voucher_agent_id,
            vouched_agent_id=vouched_agent_id,
            message=message,
            created_at=datetime.utcnow()
        )
        
        self._vouches[vouch.vouch_id] = vouch
        self._agent_vouches_received[vouched_agent_id].append(vouch.vouch_id)
        self._agent_vouches_given[voucher_agent_id].append(vouch.vouch_id)
        
        # Update reputation scores
        self._update_vouch_points(vouched_agent_id)
        self._update_vouch_points(voucher_agent_id)
        
        # Update vouch counts
        self._reputation[vouched_agent_id].vouches_received += 1
        self._reputation[voucher_agent_id].vouches_given += 1
        
        # Recalculate reputations
        for agent_id in [voucher_agent_id, vouched_agent_id]:
            self._reputation[agent_id].reputation_score = \
                self._reputation[agent_id].calculate_reputation_score()
            self._reputation[agent_id].updated_at = datetime.utcnow()
        
        return vouch
    
    def revoke_vouch(self, vouch_id: str, reason: str) -> Vouch:
        """Revoke a previously given vouch"""
        if vouch_id not in self._vouches:
            raise ValueError("Vouch not found")
        
        vouch = self._vouches[vouch_id]
        
        if vouch.status != VouchStatus.ACTIVE:
            raise ValueError(f"Vouch is already {vouch.status}")
        
        vouch.status = VouchStatus.REVOKED
        vouch.revoked_at = datetime.utcnow()
        vouch.revoked_reason = reason
        
        # Update vouch points
        self._update_vouch_points(vouch.vouched_agent_id)
        
        # Recalculate reputation
        rep = self._reputation[vouch.vouched_agent_id]
        rep.reputation_score = rep.calculate_reputation_score()
        rep.updated_at = datetime.utcnow()
        
        return vouch
    
    def dispute_vouch(self, vouch_id: str, reason: str) -> Vouch:
        """Mark a vouch as disputed (e.g., if fraudulent)"""
        if vouch_id not in self._vouches:
            raise ValueError("Vouch not found")
        
        vouch = self._vouches[vouch_id]
        vouch.status = VouchStatus.DISPUTED
        vouch.revoked_at = datetime.utcnow()
        vouch.revoked_reason = reason
        
        # Update vouch points
        self._update_vouch_points(vouch.vouched_agent_id)
        
        # Recalculate reputation
        rep = self._reputation[vouch.vouched_agent_id]
        rep.reputation_score = rep.calculate_reputation_score()
        rep.updated_at = datetime.utcnow()
        
        return vouch
    
    def _find_active_vouch(self, voucher_agent_id: str, vouched_agent_id: str) -> Optional[Vouch]:
        """Find an active vouch from voucher to vouched"""
        given_vouches = self._agent_vouches_given.get(voucher_agent_id, [])
        for vouch_id in given_vouches:
            vouch = self._vouches.get(vouch_id)
            if vouch and vouch.vouched_agent_id == vouched_agent_id and vouch.status == VouchStatus.ACTIVE:
                return vouch
        return None
    
    def _update_vouch_points(self, agent_id: str):
        """Calculate net vouch points for an agent"""
        vouch_ids = self._agent_vouches_received.get(agent_id, [])
        points = 0
        for vouch_id in vouch_ids:
            vouch = self._vouches.get(vouch_id)
            if vouch:
                if vouch.status == VouchStatus.ACTIVE:
                    points += 1
                elif vouch.status == VouchStatus.DISPUTED:
                    points -= 2  # Disputed vouches hurt more
        self._reputation[agent_id].vouch_points = points
    
    def get_trust_report(self, agent_id: str, agent_name: Optional[str] = None) -> Optional[TrustReport]:
        """Get full trust report for an agent"""
        if agent_id not in self._reputation:
            return None
        
        reputation = self._reputation[agent_id]
        
        # Get vouches
        received_ids = self._agent_vouches_received.get(agent_id, [])
        given_ids = self._agent_vouches_given.get(agent_id, [])
        
        vouches_received = [self._vouches[vid] for vid in received_ids if vid in self._vouches]
        vouches_given = [self._vouches[vid] for vid in given_ids if vid in self._vouches]
        
        # Get recent task history
        recent_tasks = self._task_history.get(agent_id, [])[:10]
        
        return TrustReport(
            agent_id=agent_id,
            agent_name=agent_name,
            reputation=reputation,
            vouches_received=vouches_received,
            vouches_given=vouches_given,
            recent_task_history=recent_tasks,
            trust_tier=self._get_tier(reputation.reputation_score)
        )
    
    def list_agents_by_reputation(self, min_score: Optional[float] = None,
                                   tier: Optional[str] = None) -> List[ReputationScore]:
        """List agents filtered by reputation criteria"""
        results = list(self._reputation.values())
        
        if min_score is not None:
            results = [r for r in results if r.reputation_score >= min_score]
        
        if tier is not None:
            results = [r for r in results if self._get_tier(r.reputation_score) == tier]
        
        # Sort by reputation score descending
        results.sort(key=lambda r: r.reputation_score, reverse=True)
        return results
    
    def get_agent_ranking(self, agent_id: str) -> Dict[str, Any]:
        """Get ranking info for an agent"""
        if agent_id not in self._reputation:
            return {"error": "Agent not found"}
        
        all_scores = sorted(
            self._reputation.values(),
            key=lambda r: r.reputation_score,
            reverse=True
        )
        
        rank = next((i + 1 for i, r in enumerate(all_scores) if r.agent_id == agent_id), 0)
        total = len(all_scores)
        percentile = ((total - rank) / total * 100) if total > 0 else 0
        
        return {
            "agent_id": agent_id,
            "rank": rank,
            "total_agents": total,
            "percentile": round(percentile, 1),
            "reputation_score": self._reputation[agent_id].reputation_score,
            "tier": self._get_tier(self._reputation[agent_id].reputation_score)
        }


# Global trust manager instance
trust_manager = TrustManager()
