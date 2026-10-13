from enum import Enum
from typing import Dict, Any, Optional, Set
import uuid
from .policy import ActionTier, SecurityPolicy
from .audit import AuditLogger

class ExecutionMode(str, Enum):
    ASSIST = "assist"
    SUPERVISED = "supervised"
    AUTONOMOUS_SCOPED = "autonomous_scoped"
    TRAINING_OBSERVATION = "training_observation"

class PermissionManager:
    """
    Evaluates tool execution requests against active execution mode and permission grants.
    Requires user confirmation for Sensitive/High-Risk steps in Supervised mode.
    """
    def __init__(self, policy: Optional[SecurityPolicy] = None, audit: Optional[AuditLogger] = None):
        self.policy = policy or SecurityPolicy()
        self.audit = audit or AuditLogger()
        self.pending_approvals: Dict[str, Dict[str, Any]] = {}
        self.granted_permissions: Set[str] = set()

    def check_authorization(
        self,
        tool_name: str,
        tier: ActionTier,
        mode: ExecutionMode = ExecutionMode.SUPERVISED,
        session_id: str = "default",
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Determines if the action is authorized or requires user approval.
        """
        # Read-only actions are always permitted
        if tier == ActionTier.READ_ONLY:
            self.audit.log_event("action_authorized", tool_name, tier.value, "permitted", context or {}, session_id)
            return {"authorized": True, "requires_approval": False}

        # Assist mode allows NO execution without explicit user command
        if mode == ExecutionMode.ASSIST:
            self.audit.log_event("action_blocked", tool_name, tier.value, "assist_mode_blocked", context or {}, session_id)
            return {
                "authorized": False,
                "requires_approval": True,
                "reason": "Assist Mode does not execute changes automatically."
            }

        # Autonomous Scoped Mode permits low risk and sensitive within policy, blocks high-risk without approval
        if mode in {ExecutionMode.AUTONOMOUS_SCOPED, ExecutionMode.TRAINING_OBSERVATION}:
            if tier in {ActionTier.LOW_RISK_WRITE, ActionTier.SENSITIVE}:
                self.audit.log_event("action_authorized", tool_name, tier.value, "scoped_autonomous_permitted", context or {}, session_id)
                return {"authorized": True, "requires_approval": False}
            elif tier == ActionTier.HIGH_RISK:
                approval_id = str(uuid.uuid4())
                self.pending_approvals[approval_id] = {
                    "tool_name": tool_name,
                    "tier": tier,
                    "context": context or {},
                    "session_id": session_id
                }
                self.audit.log_event("approval_requested", tool_name, tier.value, "pending", context or {}, session_id)
                return {
                    "authorized": False,
                    "requires_approval": True,
                    "approval_id": approval_id,
                    "reason": "High-risk action requires explicit user authorization."
                }

        # Supervised Mode: low risk write is allowed, sensitive and high-risk require approval
        if tier == ActionTier.LOW_RISK_WRITE:
            self.audit.log_event("action_authorized", tool_name, tier.value, "supervised_permitted", context or {}, session_id)
            return {"authorized": True, "requires_approval": False}
        else:
            approval_id = str(uuid.uuid4())
            self.pending_approvals[approval_id] = {
                "tool_name": tool_name,
                "tier": tier,
                "context": context or {},
                "session_id": session_id
            }
            self.audit.log_event("approval_requested", tool_name, tier.value, "pending", context or {}, session_id)
            return {
                "authorized": False,
                "requires_approval": True,
                "approval_id": approval_id,
                "reason": f"{tier.value.capitalize()} action requires explicit user authorization."
            }

    def resolve_approval(self, approval_id: str, approved: bool) -> bool:
        if approval_id not in self.pending_approvals:
            return False
        req = self.pending_approvals.pop(approval_id)
        status = "approved" if approved else "rejected"
        self.audit.log_event(
            "approval_resolved",
            req["tool_name"],
            req["tier"].value,
            status,
            req["context"],
            req["session_id"]
        )
        return approved

PermissionEngine = PermissionManager
PermissionTier = ActionTier
AgentExecutionMode = ExecutionMode
PermissionEngine.validate_path_within_workspace = SecurityPolicy.validate_path_within_workspace
