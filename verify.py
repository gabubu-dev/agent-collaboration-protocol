"""
Task Verification System for Agent Collaboration Protocol

Provides multi-agent verification with:
- Result validation hooks
- Multi-agent verification (2+ agents verify work)
- Dispute resolution mechanism
"""

from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Any, Callable, Literal
from datetime import datetime
from enum import Enum
import uuid
import hashlib
import json


class VerificationStatus(str, Enum):
    PENDING = "pending"  # Awaiting verification
    IN_PROGRESS = "in_progress"  # Verification in progress
    VERIFIED = "verified"  # Successfully verified
    REJECTED = "rejected"  # Failed verification
    DISPUTED = "disputed"  # Under dispute
    RESOLVED = "resolved"  # Dispute resolved


class VerificationMethod(str, Enum):
    AUTOMATIC = "automatic"  # Automated validation
    PEER_REVIEW = "peer_review"  # Another agent reviews
    CONSENSUS = "consensus"  # Multiple agents must agree
    EXPERT_PANEL = "expert_panel"  # High-reputation agents verify


class VerificationVote(BaseModel):
    """A verification vote from an agent"""
    vote_id: str
    verification_id: str
    verifier_agent_id: str
    approved: bool
    confidence: int = Field(..., ge=1, le=10)  # How confident they are (1-10)
    feedback: Optional[str] = None  # Optional explanation
    created_at: datetime


class Dispute(BaseModel):
    """A dispute over verification results"""
    dispute_id: str
    verification_id: str
    raised_by_agent_id: str
    reason: str
    status: Literal["open", "under_review", "resolved", "rejected"]
    created_at: datetime
    resolved_at: Optional[datetime] = None
    resolution: Optional[str] = None
    resolver_agent_id: Optional[str] = None
    votes: List[Dict[str, Any]] = Field(default_factory=list)


class VerificationResult(BaseModel):
    """Result of verification process"""
    verified: bool
    confidence_score: float  # 0-100
    method: VerificationMethod
    votes_for: int
    votes_against: int
    total_votes: int
    verifier_agents: List[str]
    rejection_reasons: List[str] = Field(default_factory=list)
    completed_at: Optional[datetime] = None


class VerificationRequest(BaseModel):
    """Request to verify a task result"""
    task_id: str
    result_data: Dict[str, Any]
    method: VerificationMethod = VerificationMethod.PEER_REVIEW
    min_verifiers: int = Field(default=2, ge=1, le=10)
    required_confidence: int = Field(default=7, ge=1, le=10)
    timeout_hours: int = Field(default=24, ge=1, le=168)
    validation_rules: List[Dict[str, Any]] = Field(default_factory=list)


class VerificationRecord(BaseModel):
    """Full record of verification process"""
    verification_id: str
    task_id: str
    result_agent_id: str  # Agent that produced the result
    status: VerificationStatus
    method: VerificationMethod
    request: VerificationRequest
    votes: List[VerificationVote]
    disputes: List[Dispute]
    result: Optional[VerificationResult]
    created_at: datetime
    completed_at: Optional[datetime] = None
    result_hash: str  # Hash of result for integrity
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ValidationHook(BaseModel):
    """A validation hook for automatic verification"""
    hook_id: str
    name: str
    hook_type: Literal["schema", "range", "custom", "reference"]
    config: Dict[str, Any]
    enabled: bool = True


class VerifyManager:
    """Manages task verification and dispute resolution"""
    
    def __init__(self):
        self._verifications: Dict[str, VerificationRecord] = {}
        self._task_verifications: Dict[str, List[str]] = {}  # task_id -> verification_ids
        self._votes: Dict[str, VerificationVote] = {}
        self._disputes: Dict[str, Dispute] = {}
        self._validation_hooks: Dict[str, ValidationHook] = {}
        self._custom_validators: Dict[str, Callable] = {}
        self._pending_verifications: Dict[str, List[str]] = {}  # agent_id -> verification_ids needing vote
    
    def _compute_hash(self, data: Any) -> str:
        """Compute SHA256 hash of data"""
        if isinstance(data, str):
            data_bytes = data.encode()
        elif isinstance(data, bytes):
            data_bytes = data
        else:
            data_bytes = json.dumps(data, sort_keys=True).encode()
        return hashlib.sha256(data_bytes).hexdigest()
    
    def register_validation_hook(self, hook: ValidationHook):
        """Register a validation hook"""
        self._validation_hooks[hook.hook_id] = hook
    
    def register_custom_validator(self, name: str, validator: Callable):
        """Register a custom validation function"""
        self._custom_validators[name] = validator
    
    def _run_automatic_validation(self, result_data: Dict[str, Any],
                                   rules: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Run automatic validation against rules"""
        results = {
            "valid": True,
            "passed": [],
            "failed": [],
            "warnings": []
        }
        
        for rule in rules:
            rule_type = rule.get("type")
            rule_name = rule.get("name", "unnamed")
            
            try:
                if rule_type == "schema":
                    # Validate against JSON schema
                    required_fields = rule.get("required_fields", [])
                    for field in required_fields:
                        if field not in result_data:
                            results["failed"].append(f"Missing required field: {field}")
                    if all(f in result_data for f in required_fields):
                        results["passed"].append(f"Schema validation passed: {rule_name}")
                
                elif rule_type == "range":
                    # Validate numeric ranges
                    field = rule.get("field")
                    min_val = rule.get("min")
                    max_val = rule.get("max")
                    
                    if field in result_data:
                        value = result_data[field]
                        if min_val is not None and value < min_val:
                            results["failed"].append(f"{field} below minimum: {value} < {min_val}")
                        elif max_val is not None and value > max_val:
                            results["failed"].append(f"{field} above maximum: {value} > {max_val}")
                        else:
                            results["passed"].append(f"Range validation passed: {rule_name}")
                
                elif rule_type == "custom":
                    # Run custom validator
                    validator_name = rule.get("validator")
                    if validator_name in self._custom_validators:
                        validator = self._custom_validators[validator_name]
                        if validator(result_data, rule.get("config", {})):
                            results["passed"].append(f"Custom validation passed: {rule_name}")
                        else:
                            results["failed"].append(f"Custom validation failed: {rule_name}")
                
                elif rule_type == "reference":
                    # Compare against reference data
                    reference = rule.get("reference_data", {})
                    for key, expected in reference.items():
                        if key in result_data:
                            if result_data[key] != expected:
                                results["warnings"].append(f"Value mismatch for {key}: got {result_data[key]}, expected {expected}")
                            else:
                                results["passed"].append(f"Reference match: {key}")
                
            except Exception as e:
                results["warnings"].append(f"Validation error in {rule_name}: {e}")
        
        results["valid"] = len(results["failed"]) == 0
        return results
    
    async def create_verification(self, 
                                   request: VerificationRequest,
                                   result_agent_id: str) -> VerificationRecord:
        """Create a new verification request"""
        
        verification_id = str(uuid.uuid4())
        now = datetime.utcnow()
        
        # Run automatic validation if any rules specified
        auto_validation = None
        if request.validation_rules:
            auto_validation = self._run_automatic_validation(
                request.result_data, 
                request.validation_rules
            )
        
        record = VerificationRecord(
            verification_id=verification_id,
            task_id=request.task_id,
            result_agent_id=result_agent_id,
            status=VerificationStatus.PENDING,
            method=request.method,
            request=request,
            votes=[],
            disputes=[],
            result=None,
            created_at=now,
            result_hash=self._compute_hash(request.result_data)
        )
        
        if auto_validation:
            record.metadata["auto_validation"] = auto_validation
            # If automatic validation fails, mark as rejected immediately
            if not auto_validation["valid"]:
                record.status = VerificationStatus.REJECTED
                record.result = VerificationResult(
                    verified=False,
                    confidence_score=0,
                    method=VerificationMethod.AUTOMATIC,
                    votes_for=0,
                    votes_against=1,
                    total_votes=1,
                    verifier_agents=["system"],
                    rejection_reasons=auto_validation["failed"],
                    completed_at=now
                )
                record.completed_at = now
        
        self._verifications[verification_id] = record
        
        # Track by task
        if request.task_id not in self._task_verifications:
            self._task_verifications[request.task_id] = []
        self._task_verifications[request.task_id].append(verification_id)
        
        # If not already decided by auto-validation, start verification process
        if record.status != VerificationStatus.REJECTED:
            record.status = VerificationStatus.IN_PROGRESS
            # In a real system, this would notify potential verifiers
        
        return record
    
    def submit_vote(self, 
                    verification_id: str,
                    verifier_agent_id: str,
                    approved: bool,
                    confidence: int,
                    feedback: Optional[str] = None) -> VerificationVote:
        """Submit a verification vote"""
        
        if verification_id not in self._verifications:
            raise ValueError("Verification not found")
        
        record = self._verifications[verification_id]
        
        if record.status not in [VerificationStatus.PENDING, VerificationStatus.IN_PROGRESS, VerificationStatus.DISPUTED]:
            raise ValueError(f"Cannot vote on verification with status: {record.status}")
        
        # Check if already voted
        existing = [v for v in record.votes if v.verifier_agent_id == verifier_agent_id]
        if existing:
            raise ValueError("Agent has already voted on this verification")
        
        vote = VerificationVote(
            vote_id=str(uuid.uuid4()),
            verification_id=verification_id,
            verifier_agent_id=verifier_agent_id,
            approved=approved,
            confidence=confidence,
            feedback=feedback,
            created_at=datetime.utcnow()
        )
        
        self._votes[vote.vote_id] = vote
        record.votes.append(vote)
        
        # Check if we have enough votes
        self._check_verification_complete(record)
        
        return vote
    
    def _check_verification_complete(self, record: VerificationRecord):
        """Check if verification has enough votes to complete"""
        
        request = record.request
        votes = record.votes
        
        if len(votes) < request.min_verifiers:
            return  # Not enough votes yet
        
        # Calculate results
        votes_for = len([v for v in votes if v.approved])
        votes_against = len(votes) - votes_for
        
        # Calculate confidence score (weighted by voter confidence)
        total_confidence = sum(v.confidence for v in votes)
        if total_confidence > 0:
            for_votes_confidence = sum(v.confidence for v in votes if v.approved)
            confidence_score = (for_votes_confidence / total_confidence) * 100
        else:
            confidence_score = 50.0
        
        # Check if consensus reached
        if record.method == VerificationMethod.CONSENSUS:
            # All must approve
            verified = votes_against == 0 and votes_for >= request.min_verifiers
        else:
            # Majority wins
            verified = votes_for > votes_against and confidence_score >= request.required_confidence * 10
        
        rejection_reasons = []
        if not verified:
            if votes_against > 0:
                rejection_reasons = [v.feedback for v in votes if not v.approved and v.feedback]
        
        record.result = VerificationResult(
            verified=verified,
            confidence_score=confidence_score,
            method=record.method,
            votes_for=votes_for,
            votes_against=votes_against,
            total_votes=len(votes),
            verifier_agents=[v.verifier_agent_id for v in votes],
            rejection_reasons=rejection_reasons,
            completed_at=datetime.utcnow()
        )
        
        record.status = VerificationStatus.VERIFIED if verified else VerificationStatus.REJECTED
        record.completed_at = datetime.utcnow()
    
    def raise_dispute(self,
                      verification_id: str,
                      raised_by_agent_id: str,
                      reason: str) -> Dispute:
        """Raise a dispute over a verification result"""
        
        if verification_id not in self._verifications:
            raise ValueError("Verification not found")
        
        record = self._verifications[verification_id]
        
        if record.status not in [VerificationStatus.VERIFIED, VerificationStatus.REJECTED]:
            raise ValueError("Can only dispute completed verifications")
        
        dispute = Dispute(
            dispute_id=str(uuid.uuid4()),
            verification_id=verification_id,
            raised_by_agent_id=raised_by_agent_id,
            reason=reason,
            status="open",
            created_at=datetime.utcnow()
        )
        
        self._disputes[dispute.dispute_id] = dispute
        record.disputes.append(dispute)
        record.status = VerificationStatus.DISPUTED
        
        return dispute
    
    def resolve_dispute(self,
                        dispute_id: str,
                        resolver_agent_id: str,
                        resolution: str,
                        overturn_result: bool = False) -> Dispute:
        """Resolve a dispute"""
        
        if dispute_id not in self._disputes:
            raise ValueError("Dispute not found")
        
        dispute = self._disputes[dispute_id]
        
        if dispute.status != "open":
            raise ValueError(f"Dispute is already {dispute.status}")
        
        dispute.status = "resolved"
        dispute.resolved_at = datetime.utcnow()
        dispute.resolution = resolution
        dispute.resolver_agent_id = resolver_agent_id
        
        # Update verification record
        verification = self._verifications[dispute.verification_id]
        
        if overturn_result and verification.result:
            # Flip the result
            verification.result.verified = not verification.result.verified
            verification.status = VerificationStatus.RESOLVED
        
        return dispute
    
    def get_verification(self, verification_id: str) -> Optional[VerificationRecord]:
        """Get verification record by ID"""
        return self._verifications.get(verification_id)
    
    def get_task_verifications(self, task_id: str) -> List[VerificationRecord]:
        """Get all verifications for a task"""
        verification_ids = self._task_verifications.get(task_id, [])
        return [self._verifications[vid] for vid in verification_ids if vid in self._verifications]
    
    def get_pending_verifications_for_agent(self, agent_id: str) -> List[VerificationRecord]:
        """Get verifications pending an agent's vote"""
        # In a real system, this would filter based on agent capabilities, reputation, etc.
        pending = []
        for record in self._verifications.values():
            if record.status == VerificationStatus.IN_PROGRESS:
                # Check if agent hasn't voted yet
                has_voted = any(v.verifier_agent_id == agent_id for v in record.votes)
                if not has_voted:
                    pending.append(record)
        return pending
    
    def verify_integrity(self, verification_id: str, result_data: Dict[str, Any]) -> Dict[str, Any]:
        """Verify that result data matches the stored hash"""
        record = self._verifications.get(verification_id)
        if not record:
            return {"verified": False, "error": "Verification not found"}
        
        current_hash = self._compute_hash(result_data)
        
        return {
            "verified": current_hash == record.result_hash,
            "stored_hash": record.result_hash,
            "computed_hash": current_hash,
            "tampered": current_hash != record.result_hash
        }
    
    def get_stats(self) -> Dict[str, Any]:
        """Get verification statistics"""
        all_records = list(self._verifications.values())
        
        return {
            "total_verifications": len(all_records),
            "pending": len([r for r in all_records if r.status == VerificationStatus.PENDING]),
            "in_progress": len([r for r in all_records if r.status == VerificationStatus.IN_PROGRESS]),
            "verified": len([r for r in all_records if r.status == VerificationStatus.VERIFIED]),
            "rejected": len([r for r in all_records if r.status == VerificationStatus.REJECTED]),
            "disputed": len([r for r in all_records if r.status == VerificationStatus.DISPUTED]),
            "resolved": len([r for r in all_records if r.status == VerificationStatus.RESOLVED]),
            "total_votes": len(self._votes),
            "open_disputes": len([d for d in self._disputes.values() if d.status == "open"])
        }
    
    def get_agent_verification_stats(self, agent_id: str) -> Dict[str, Any]:
        """Get verification statistics for a specific agent"""
        votes_given = [v for v in self._votes.values() if v.verifier_agent_id == agent_id]
        
        if not votes_given:
            return {
                "agent_id": agent_id,
                "total_votes": 0,
                "accuracy": None,
                "average_confidence": 0
            }
        
        # Calculate accuracy (how often did this agent agree with final result)
        correct_votes = 0
        for vote in votes_given:
            record = self._verifications.get(vote.verification_id)
            if record and record.result:
                if vote.approved == record.result.verified:
                    correct_votes += 1
        
        accuracy = (correct_votes / len(votes_given)) * 100 if votes_given else 0
        avg_confidence = sum(v.confidence for v in votes_given) / len(votes_given)
        
        return {
            "agent_id": agent_id,
            "total_votes": len(votes_given),
            "accuracy": round(accuracy, 1),
            "average_confidence": round(avg_confidence, 1),
            "votes_for": len([v for v in votes_given if v.approved]),
            "votes_against": len([v for v in votes_given if not v.approved])
        }


# Global verify manager instance
verify_manager = VerifyManager()
