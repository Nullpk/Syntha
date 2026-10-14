import time
import logging
from enum import Enum
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from nexus_ai.providers.base import LLMProvider

logger = logging.getLogger("nexus.agent.teacher")

class LearningState(str, Enum):
    TASK_RECEIVED = "TASK_RECEIVED"
    CAPABILITY_CHECK = "CAPABILITY_CHECK"
    STUDENT_PLANNING = "STUDENT_PLANNING"
    STUDENT_EXECUTING = "STUDENT_EXECUTING"
    STUDENT_VERIFYING = "STUDENT_VERIFYING"
    TEACHER_REQUESTED = "TEACHER_REQUESTED"
    AWAITING_TEACHER_CONSENT = "AWAITING_TEACHER_CONSENT"
    TEACHER_PLANNING = "TEACHER_PLANNING"
    TEACHER_EXECUTING = "TEACHER_EXECUTING"
    TEACHER_VERIFYING = "TEACHER_VERIFYING"
    TRAJECTORY_REVIEW = "TRAJECTORY_REVIEW"
    SKILL_EXTRACTION = "SKILL_EXTRACTION"
    DATASET_ELIGIBILITY_CHECK = "DATASET_ELIGIBILITY_CHECK"
    LEARNING_CAPTURED = "LEARNING_CAPTURED"
    TASK_COMPLETED = "TASK_COMPLETED"
    TASK_FAILED = "TASK_FAILED"
    TASK_CANCELLED = "TASK_CANCELLED"

class EscalationPolicy(str, Enum):
    LOCAL_ONLY = "LOCAL_ONLY"
    ASK_BEFORE_ESCALATION = "ASK_BEFORE_ESCALATION"
    APPROVED_AUTO_ESCALATION = "APPROVED_AUTO_ESCALATION"
    MANUAL_TEACHER = "MANUAL_TEACHER"

class TeacherExecutionStage(str, Enum):
    TEACHER_ANSWERED = "TEACHER_ANSWERED"
    TEACHER_GENERATED_PLAN = "TEACHER_GENERATED_PLAN"
    TEACHER_CALLED_TOOL = "TEACHER_CALLED_TOOL"
    TOOL_EXECUTED_SUCCESSFULLY = "TOOL_EXECUTED_SUCCESSFULLY"
    FINAL_OBJECTIVE_VERIFIED = "FINAL_OBJECTIVE_VERIFIED"

class TeacherSelection(BaseModel):
    provider_id: str
    model_id: str
    display_name: str
    tool_support: bool = True
    vision_support: bool = True
    context_limit: int = 128000
    cost_policy: str = "standard"

# Canonical provider model defaults
PROVIDER_DEFAULT_MODELS: Dict[str, str] = {
    "claude": "claude-3-5-sonnet-20241022",
    "anthropic": "claude-3-5-sonnet-20241022",
    "openai": "gpt-4o",
    "gemini": "gemini-2.5-flash",
    "google": "gemini-2.5-flash",
    "ollama": "llama3.2:3b",
    "nullpk": "nullpk-3b"
}

class EscalationDecision(BaseModel):
    should_escalate: bool
    reason: str
    requires_consent: bool = False
    target_teacher: Optional[TeacherSelection] = None

class TeacherController:
    """
    Orchestrates the Teacher-Student learning lifecycle with explicit state transitions
    and strictly typed cross-provider routing.
    """
    def __init__(self):
        self.state_history: List[Dict[str, Any]] = []

    def record_state_transition(
        self,
        task_id: str,
        from_state: Optional[LearningState],
        to_state: LearningState,
        details: Optional[Dict[str, Any]] = None
    ):
        entry = {
            "task_id": task_id,
            "from_state": from_state.value if from_state else None,
            "to_state": to_state.value,
            "timestamp": time.time(),
            "details": details or {}
        }
        self.state_history.append(entry)
        logger.info(f"[TeacherController] State transition: {entry['from_state']} -> {to_state.value} (task {task_id})")

    def resolve_teacher_selection(
        self,
        provider: LLMProvider,
        requested_model_id: Optional[str] = None
    ) -> TeacherSelection:
        """
        Guarantees that the requested model belongs strictly to the selected provider.
        Prevents cross-provider pollution (e.g. sending 'gemini' model name to Claude).
        """
        p_name = provider.name.lower()
        p_id = provider.id.lower()

        # Identify provider family
        family = "openai"
        if "anthropic" in p_name or "claude" in p_name or "claude" in p_id:
            family = "claude"
        elif "gemini" in p_name or "google" in p_name or "gemini" in p_id:
            family = "gemini"
        elif "ollama" in p_name or "ollama" in p_id:
            family = "ollama"

        # Validate whether requested_model_id belongs to this provider family
        valid_model_id = None
        if requested_model_id:
            m_low = requested_model_id.lower()
            if family == "claude" and ("claude" in m_low or "sonnet" in m_low or "haiku" in m_low or "opus" in m_low):
                valid_model_id = requested_model_id
            elif family == "gemini" and ("gemini" in m_low or "flash" in m_low or "pro" in m_low):
                valid_model_id = requested_model_id
            elif family == "openai" and ("gpt" in m_low or "o1" in m_low or "o3" in m_low):
                valid_model_id = requested_model_id

        if not valid_model_id:
            valid_model_id = PROVIDER_DEFAULT_MODELS.get(family, "gpt-4o")

        return TeacherSelection(
            provider_id=family,
            model_id=valid_model_id,
            display_name=f"{family.capitalize()} ({valid_model_id})",
            tool_support=True,
            vision_support=True
        )

    def evaluate_escalation(
        self,
        user_message: str,
        student_failed: bool = False,
        missing_capabilities: Optional[List[str]] = None,
        is_training_mode: bool = False,
        teacher_provider: Optional[LLMProvider] = None,
        teacher_id: Optional[str] = None,
        policy: EscalationPolicy = EscalationPolicy.ASK_BEFORE_ESCALATION,
        user_has_consented: bool = False
    ) -> EscalationDecision:
        """
        Evaluates whether a task should escalate to a cloud Teacher.
        Enforces user privacy policy (LOCAL_ONLY, ASK_BEFORE_ESCALATION, APPROVED_AUTO_ESCALATION, MANUAL_TEACHER).
        """
        msg_low = user_message.lower()
        explicit_teacher = "@teacher" in msg_low or msg_low.startswith("teacher:") or "ask teacher" in msg_low

        if not teacher_provider:
            return EscalationDecision(
                should_escalate=False,
                reason="No Teacher provider is configured in Nexus settings."
            )

        # 1. LOCAL_ONLY policy strictly prohibits any external cloud escalation
        if policy == EscalationPolicy.LOCAL_ONLY:
            return EscalationDecision(
                should_escalate=False,
                reason="Escalation blocked: user privacy policy is set to LOCAL_ONLY."
            )

        # 2. MANUAL_TEACHER: only escalate if user explicitly prompted with teacher prefix/@teacher
        if policy == EscalationPolicy.MANUAL_TEACHER and not explicit_teacher:
            return EscalationDecision(
                should_escalate=False,
                reason="Escalation blocked: MANUAL_TEACHER policy requires explicit @teacher prompt."
            )

        selection = self.resolve_teacher_selection(teacher_provider, teacher_id)

        # 3. Explicit request by user
        if explicit_teacher:
            return EscalationDecision(
                should_escalate=True,
                reason="User explicitly requested Teacher assistance.",
                requires_consent=False,
                target_teacher=selection
            )

        # 4. Student failure or missing capabilities in training mode
        trigger = (student_failed or bool(missing_capabilities)) and is_training_mode
        if trigger:
            if policy == EscalationPolicy.ASK_BEFORE_ESCALATION and not user_has_consented:
                return EscalationDecision(
                    should_escalate=False,
                    reason="User consent required before transferring task data to external Teacher provider.",
                    requires_consent=True,
                    target_teacher=selection
                )
            return EscalationDecision(
                should_escalate=True,
                reason="Student failure in training mode; escalation authorized by policy.",
                requires_consent=False,
                target_teacher=selection
            )

        return EscalationDecision(
            should_escalate=False,
            reason="Task should be handled autonomously by Nullpk."
        )

# Global singleton
teacher_controller = TeacherController()
