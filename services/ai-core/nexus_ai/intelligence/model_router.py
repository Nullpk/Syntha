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
    BALANCED = "BALANCED"                 # Balance local for simple queries, frontier teacher for complex coding/agent tasks
    QUALITY_FIRST = "QUALITY_FIRST"       # Direct frontier teacher for maximum capabilities
    MAX_PERFORMANCE = "QUALITY_FIRST"     # Alias for backwards compatibility
    COST_OPTIMIZED = "COST_OPTIMIZED"     # Minimize API spend, prioritize local
    MANUAL = "MANUAL"                     # Strict user-selected model

class ProviderErrorType(str, Enum):
    AUTHENTICATION_ERROR = "AUTHENTICATION_ERROR"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    RATE_LIMIT = "RATE_LIMIT"
    TIMEOUT = "TIMEOUT"
    UNAVAILABLE_MODEL = "UNAVAILABLE_MODEL"
    CONNECTION_ERROR = "CONNECTION_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    UNKNOWN = "UNKNOWN"

class ProviderFailureReport(BaseModel):
    provider_id: str
    model_id: str
    error_type: ProviderErrorType
    raw_error: str
    retry_allowed: bool
    fallback_suggested: Optional[str] = None

class RoutingDecision(BaseModel):
    selected_model_id: str
    selected_provider_id: str
    is_local: bool
    policy_used: RoutingPolicy
    reason: str
    estimated_cost_usd: float = 0.0
    fallback_models: List[str] = Field(default_factory=list)

class IntelligentModelRouter:
    def __init__(self, default_policy: RoutingPolicy = RoutingPolicy.LOCAL_PREFERRED):
        self.default_policy = default_policy
        self.registry = capability_registry
        self.tracker = cost_tracker

    def classify_provider_failure(self, error: Exception, provider_id: str, model_id: str) -> ProviderFailureReport:
        msg = str(error).lower()
        if any(w in msg for w in ["401", "unauthorized", "invalid api key", "authentication", "api_key"]):
            err_type = ProviderErrorType.AUTHENTICATION_ERROR
            retry = False
        elif any(w in msg for w in ["quota", "insufficient_quota", "credit", "balance", "resource_exhausted"]):
            err_type = ProviderErrorType.QUOTA_EXCEEDED
            retry = False
        elif any(w in msg for w in ["429", "rate limit", "too many requests"]):
            err_type = ProviderErrorType.RATE_LIMIT
            retry = True
        elif any(w in msg for w in ["timeout", "timed out", "deadline exceeded"]):
            err_type = ProviderErrorType.TIMEOUT
            retry = True
        elif any(w in msg for w in ["model not found", "does not exist", "unsupported model", "404"]):
            err_type = ProviderErrorType.UNAVAILABLE_MODEL
            retry = False
        elif any(w in msg for w in ["connection", "econnrefused", "getaddrinfo", "network"]):
            err_type = ProviderErrorType.CONNECTION_ERROR
            retry = True
        else:
            err_type = ProviderErrorType.INTERNAL_ERROR
            retry = False

        # Suggest fallback model
        fallback = None
        if provider_id != "nullpk":
            fallback = "nullpk-1.5b"
        elif provider_id == "claude":
            fallback = "gemini-2.5-pro"
        elif provider_id == "openai":
            fallback = "claude-3-7-sonnet"

        return ProviderFailureReport(
            provider_id=provider_id,
            model_id=model_id,
            error_type=err_type,
            raw_error=str(error),
            retry_allowed=retry,
            fallback_suggested=fallback
        )

    def route_task(
        self,
        objective: str,
        requires_tools: bool = True,
        requires_vision: bool = False,
        estimated_context_tokens: int = 2000,
        policy: Optional[RoutingPolicy] = None,
        preferred_local_model: str = "nullpk-1.5b",
        teacher_model: str = "claude-3-7-sonnet",
        manual_model: Optional[str] = None
    ) -> RoutingDecision:
        active_policy = policy or self.default_policy

        # 0. MANUAL POLICY
        if active_policy == RoutingPolicy.MANUAL:
            chosen = manual_model or preferred_local_model
            prof = self.registry.get_profile(chosen)
            is_local = prof.is_local if prof else (chosen.startswith("nullpk"))
            return RoutingDecision(
                selected_model_id=chosen,
                selected_provider_id=prof.provider_id if prof else ("nullpk" if is_local else "cloud"),
                is_local=is_local,
                policy_used=active_policy,
                reason=f"Manual user selection: {chosen}.",
                estimated_cost_usd=0.0 if is_local else 0.01
            )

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
            if v_profile and self.registry.is_hardware_feasible("nullpk-3b") and active_policy not in (RoutingPolicy.QUALITY_FIRST, RoutingPolicy.MAX_PERFORMANCE):
                return RoutingDecision(
                    selected_model_id="nullpk-3b",
                    selected_provider_id="nullpk",
                    is_local=True,
                    policy_used=active_policy,
                    reason="Task requires vision: local multimodal coder model feasible.",
                    fallback_models=[teacher_model]
                )
            else:
                teacher_prof = self.registry.get_profile(teacher_model)
                return RoutingDecision(
                    selected_model_id=teacher_model,
                    selected_provider_id=teacher_prof.provider_id if teacher_prof else "claude",
                    is_local=False,
                    policy_used=active_policy,
                    reason="Task requires vision: escalating to frontier multimodal teacher.",
                    estimated_cost_usd=0.015,
                    fallback_models=["gemini-2.5-pro", "gpt-4o"]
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
                estimated_cost_usd=0.01,
                fallback_models=["gemini-2.5-pro"]
            )

        # 4. BALANCED POLICY: Evaluate task complexity
        if active_policy == RoutingPolicy.BALANCED:
            is_complex = any(keyword in objective.lower() for keyword in [
                "refactor", "architect", "qlora", "synthesize", "cad", "ast", "compile", "security audit", "reverse engineer"
            ]) or len(objective) > 600
            if is_complex:
                teacher_prof = self.registry.get_profile(teacher_model)
                return RoutingDecision(
                    selected_model_id=teacher_model,
                    selected_provider_id=teacher_prof.provider_id if teacher_prof else "claude",
                    is_local=False,
                    policy_used=active_policy,
                    reason="Balanced policy: task complexity warrants frontier teacher consultation.",
                    estimated_cost_usd=0.01,
                    fallback_models=[preferred_local_model]
                )
            else:
                return RoutingDecision(
                    selected_model_id=preferred_local_model,
                    selected_provider_id=local_prof.provider_id if local_prof else "nullpk",
                    is_local=True,
                    policy_used=active_policy,
                    reason="Balanced policy: standard query handled locally with zero latency and zero cost.",
                    estimated_cost_usd=0.0,
                    fallback_models=[teacher_model]
                )

        # 5. Check Hardware Feasibility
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

        # 6. LOCAL_PREFERRED & COST_OPTIMIZED
        if active_policy in (RoutingPolicy.LOCAL_PREFERRED, RoutingPolicy.COST_OPTIMIZED):
            return RoutingDecision(
                selected_model_id=preferred_local_model,
                selected_provider_id=local_prof.provider_id if local_prof else "nullpk",
                is_local=True,
                policy_used=active_policy,
                reason="Local-first: Nullpk foundation model selected for zero cost and maximum privacy.",
                estimated_cost_usd=0.0,
                fallback_models=[teacher_model]
            )

        # 7. QUALITY_FIRST / MAX_PERFORMANCE
        teacher_prof = self.registry.get_profile(teacher_model)
        return RoutingDecision(
            selected_model_id=teacher_model,
            selected_provider_id=teacher_prof.provider_id if teacher_prof else "claude",
            is_local=False,
            policy_used=active_policy,
            reason="QUALITY_FIRST policy active: frontier teacher selected.",
            estimated_cost_usd=0.015,
            fallback_models=["gemini-2.5-pro", "gpt-4o"]
        )

# Global singleton
model_router = IntelligentModelRouter()
