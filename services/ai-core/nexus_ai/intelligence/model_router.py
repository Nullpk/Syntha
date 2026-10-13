from enum import Enum
import logging
from typing import Dict, Any, Optional, Tuple, List
from pydantic import BaseModel, Field

from nexus_ai.intelligence.capability_registry import capability_registry, ModelCapabilityProfile
from nexus_ai.intelligence.cost_tracker import cost_tracker
from nexus_ai.providers.base import LLMProvider

logger = logging.getLogger("nexus.intelligence.router")

class RoutingPolicy(str, Enum):
    LOCAL_ONLY = "LOCAL_ONLY"             # 100% private, never leak to cloud
    LOCAL_PREFERRED = "LOCAL_PREFERRED"   # Try Nullpk first, escalate on verified failure
    COST_OPTIMIZED = "COST_OPTIMIZED"     # Minimize API spend
    MAX_PERFORMANCE = "MAX_PERFORMANCE"   # Direct frontier teacher for difficult tasks

class RoutingDecision(BaseModel):
    selected_model_id: str
    selected_provider_id: str
    is_local: bool
    policy_used: RoutingPolicy
    reason: str
    estimated_cost_usd: float = 0.0

class IntelligentModelRouter:
    def __init__(self, default_policy: RoutingPolicy = RoutingPolicy.LOCAL_PREFERRED):
        self.default_policy = default_policy
        self.registry = capability_registry
        self.tracker = cost_tracker

    def route_task(
        self,
        objective: str,
        requires_tools: bool = True,
        requires_vision: bool = False,
        estimated_context_tokens: int = 2000,
        policy: Optional[RoutingPolicy] = None,
        preferred_local_model: str = "nullpk-1.5b",
        teacher_model: str = "claude-3-7-sonnet"
    ) -> RoutingDecision:
        active_policy = policy or self.default_policy

        # 1. STRICT LOCAL POLICY
        if active_policy == RoutingPolicy.LOCAL_ONLY:
            profile = self.registry.get_profile(preferred_local_model)
            if profile and self.registry.is_hardware_feasible(preferred_local_model):
                return RoutingDecision(
                    selected_model_id=preferred_local_model,
                    selected_provider_id=profile.provider_id,
                    is_local=True,
                    policy_used=active_policy,
                    reason="Strict local privacy policy requested."
                )
            return RoutingDecision(
                selected_model_id="nullpk-1.5b",
                selected_provider_id="nullpk",
                is_local=True,
                policy_used=active_policy,
                reason="Defaulting to local Nullpk under LOCAL_ONLY policy."
            )

        # 2. Check Vision Requirement
        if requires_vision:
            # Check if local vision available (Nullpk 3B multimodal)
            v_profile = self.registry.get_profile("nullpk-3b")
            if v_profile and self.registry.is_hardware_feasible("nullpk-3b") and active_policy != RoutingPolicy.MAX_PERFORMANCE:
                return RoutingDecision(
                    selected_model_id="nullpk-3b",
                    selected_provider_id="nullpk",
                    is_local=True,
                    policy_used=active_policy,
                    reason="Task requires vision: local multimodal coder model feasible."
                )
            else:
                teacher_prof = self.registry.get_profile(teacher_model)
                return RoutingDecision(
                    selected_model_id=teacher_model,
                    selected_provider_id=teacher_prof.provider_id if teacher_prof else "claude",
                    is_local=False,
                    policy_used=active_policy,
                    reason="Task requires vision: escalating to frontier multimodal teacher.",
                    estimated_cost_usd=0.015
                )

        # 3. Check Context Length Overflow
        local_prof = self.registry.get_profile(preferred_local_model)
        if local_prof and estimated_context_tokens > local_prof.context_window:
            teacher_prof = self.registry.get_profile(teacher_model)
            return RoutingDecision(
                selected_model_id=teacher_model,
                selected_provider_id=teacher_prof.provider_id if teacher_prof else "claude",
                is_local=False,
                policy_used=active_policy,
                reason=f"Context tokens ({estimated_context_tokens}) exceed local model window ({local_prof.context_window}).",
                estimated_cost_usd=0.01
            )

        # 4. Check Hardware Feasibility
        if not self.registry.is_hardware_feasible(preferred_local_model):
            teacher_prof = self.registry.get_profile(teacher_model)
            return RoutingDecision(
                selected_model_id=teacher_model,
                selected_provider_id=teacher_prof.provider_id if teacher_prof else "claude",
                is_local=False,
                policy_used=active_policy,
                reason="Local hardware resources (RAM/VRAM) insufficient for local model.",
                estimated_cost_usd=0.01
            )

        # 5. Default LOCAL_PREFERRED: Nullpk wins!
        if active_policy in (RoutingPolicy.LOCAL_PREFERRED, RoutingPolicy.COST_OPTIMIZED):
            return RoutingDecision(
                selected_model_id=preferred_local_model,
                selected_provider_id=local_prof.provider_id if local_prof else "nullpk",
                is_local=True,
                policy_used=active_policy,
                reason="Local-first: Nullpk foundation model selected for zero cost and maximum privacy.",
                estimated_cost_usd=0.0
            )

        # 6. MAX_PERFORMANCE policy
        teacher_prof = self.registry.get_profile(teacher_model)
        return RoutingDecision(
            selected_model_id=teacher_model,
            selected_provider_id=teacher_prof.provider_id if teacher_prof else "claude",
            is_local=False,
            policy_used=active_policy,
            reason="MAX_PERFORMANCE policy active: frontier teacher selected.",
            estimated_cost_usd=0.015
        )

# Global singleton
model_router = IntelligentModelRouter()
