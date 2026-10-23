import time
import uuid
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict, field_serializer

from nexus_ai.agent.file_contracts import FileOutcomeContract
from nexus_ai.tools.schemas import ToolInvocation, ToolResult
from nexus_ai.security.policy import ExecutionPolicy, AgentExecutionMode

TaskExecutionMode = AgentExecutionMode

class AgentEngine(str, Enum):
    NATIVE = "native"
    OPENCODE = "opencode"

class TaskStatus(str, Enum):
    CREATED = "CREATED"
    SUBMITTED = "SUBMITTED"
    CLASSIFYING = "CLASSIFYING"
    PLANNING = "PLANNING"
    READY = "READY"
    RUNNING = "RUNNING"
    EXECUTING = "RUNNING"
    EXECUTING_TOOL = "EXECUTING_TOOL"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    WAITING_APPROVAL = "WAITING_FOR_APPROVAL"
    WAITING_FOR_RESOURCE = "WAITING_FOR_RESOURCE"
    WAITING_USER_INPUT = "WAITING_USER_INPUT"
    WAITING_TEACHER = "WAITING_TEACHER"
    EXECUTION_SETTLED = "EXECUTION_SETTLED"
    RETRYING = "RETRYING"
    RECOVERING = "RECOVERING"
    REPLANNING = "REPLANNING"
    PAUSED = "PAUSED"
    BLOCKED = "BLOCKED"
    VERIFYING = "VERIFYING"
    VERIFIED_SUCCESS = "VERIFIED_SUCCESS"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    INTERRUPTED = "INTERRUPTED"
    INCONCLUSIVE = "INCONCLUSIVE"
    AWAITING_USER_REVIEW = "AWAITING_USER_REVIEW"

class TaskStepStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"

class AgentDecisionType(str, Enum):
    TOOL_CALL = "TOOL_CALL"
    MULTI_TOOL_CALL = "MULTI_TOOL_CALL"
    CONTINUE = "CONTINUE"
    REPLAN = "REPLAN"
    REQUEST_TEACHER = "REQUEST_TEACHER"
    REQUEST_APPROVAL = "REQUEST_APPROVAL"
    FINAL_ANSWER = "FINAL_ANSWER"
    BLOCKED = "BLOCKED"

class AgentDecision(BaseModel):
    type: AgentDecisionType
    reasoning: Optional[str] = None
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    replan_reason: Optional[str] = None
    teacher_request: Optional[str] = None
    approval_description: Optional[str] = None
    proposed_result: Optional[str] = None
    blocked_reason: Optional[str] = None

class Observation(BaseModel):
    id: str = Field(default_factory=lambda: f"obs_{uuid.uuid4().hex[:12]}")
    step_id: Optional[str] = None
    tool_name: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    output: Any = None
    error: Optional[str] = None
    success: bool = True
    duration_ms: float = 0.0
    timestamp: float = Field(default_factory=time.time)

class TaskBudget(BaseModel):
    max_goal_recoveries: int = 3
    max_stalled_recoveries: int = 2
    max_steps: int = 30
    max_iterations: int = 25
    max_tool_calls: int = 50
    max_cost_usd: float = 5.0
    max_time_seconds: int = 1800 # 30 mins
    max_retries_per_step: int = 3
    max_repeated_actions: int = 3
    max_context_tokens: int = 8192


class VerificationRule(BaseModel):
    rule_type: str # file_exists, command_exit_code, substring_in_file, custom
    parameters: Dict[str, Any] = Field(default_factory=dict)
    description: str = ""

class VerificationResult(BaseModel):
    rule_type: str
    passed: bool
    evidence: Optional[str] = None
    timestamp: float = Field(default_factory=time.time)

class Artifact(BaseModel):
    id: str = Field(default_factory=lambda: f"art_{uuid.uuid4().hex[:12]}")
    task_id: str
    step_id: Optional[str] = None
    name: str
    path: str
    mime_type: str = "text/plain"
    size_bytes: int = 0
    hash_sha256: Optional[str] = None
    created_at: float = Field(default_factory=time.time)

class ApprovalRequest(BaseModel):
    id: str = Field(default_factory=lambda: f"appr_{uuid.uuid4().hex[:12]}")
    task_id: str
    step_id: Optional[str] = None
    tool_invocation: ToolInvocation
    permission_tier: str
    description: str
    status: str = "PENDING" # PENDING, APPROVED, REJECTED
    created_at: float = Field(default_factory=time.time)
    resolved_at: Optional[float] = None
    resolver_note: Optional[str] = None

class TaskStep(BaseModel):
    id: str = Field(default_factory=lambda: f"step_{uuid.uuid4().hex[:12]}")
    task_id: str
    sequence_num: int
    name: str
    description: str
    success_criteria: str = ""
    status: TaskStepStatus = TaskStepStatus.PENDING
    assigned_specialist: str = "general" # general, developer, browser, cad, researcher
    tool_invocations: List[ToolInvocation] = Field(default_factory=list)
    tool_results: List[ToolResult] = Field(default_factory=list)
    verification_rules: List[VerificationRule] = Field(default_factory=list)
    verification_results: List[VerificationResult] = Field(default_factory=list)
    retry_count: int = 0
    error: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None

class Checkpoint(BaseModel):
    id: str = Field(default_factory=lambda: f"ckpt_{uuid.uuid4().hex[:12]}")
    task_id: str
    step_index: int
    status: TaskStatus
    snapshot: Dict[str, Any] = Field(default_factory=dict)
    created_at: float = Field(default_factory=time.time)

class AgentEvent(BaseModel):
    id: str = Field(default_factory=lambda: f"evt_{uuid.uuid4().hex[:12]}")
    task_id: str
    sequence_number: int = 0
    event_type: str # status_changed, step_started, step_completed, tool_executed, approval_needed, etc.
    payload: Dict[str, Any] = Field(default_factory=dict)
    timestamp: float = Field(default_factory=time.time)

class Task(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: str = Field(default_factory=lambda: f"task_{uuid.uuid4().hex[:12]}")
    objective: str
    workspace_root: Optional[str] = None
    mode: AgentExecutionMode = AgentExecutionMode.SUPERVISED
    status: TaskStatus = TaskStatus.CREATED
    policy: ExecutionPolicy = Field(default_factory=ExecutionPolicy)
    budget: TaskBudget = Field(default_factory=TaskBudget)

    @field_serializer("policy", mode="plain")
    def serialize_policy(self, policy: Any) -> Dict[str, Any]:
        return {
            "allowed_workspaces": getattr(policy, "allowed_workspaces", []),
            "auto_approve_tiers": [t.value if hasattr(t, "value") else str(t) for t in getattr(policy, "auto_approve_tiers", [])]
        }
    steps: List[TaskStep] = Field(default_factory=list)
    current_step_index: int = 0
    active_specialist: str = "general"
    agent_engine: AgentEngine = AgentEngine.NATIVE
    engine_session_id: Optional[str] = None
    selected_model: str = "nullpk-3b"
    selected_provider: Optional[str] = None
    discovered_tool_names: List[str] = Field(default_factory=list)
    selected_skill_id: Optional[str] = None
    selected_skill_sha256: Optional[str] = None
    skill_selection_done: bool = False
    skill_selection_reason: Optional[str] = None
    teacher_enabled: bool = False
    teacher_provider_id: Optional[str] = None
    teacher_model: Optional[str] = None
    teacher_consultations: List[Dict[str, Any]] = Field(default_factory=list)
    file_outcome_contract: Optional[FileOutcomeContract] = None
    file_outcome_result: Optional[Dict[str, Any]] = None
    final_verification_rules: List[VerificationRule] = Field(default_factory=list)
    artifacts: List[Artifact] = Field(default_factory=list)
    pending_approvals: List[ApprovalRequest] = Field(default_factory=list)
    observations: List[Observation] = Field(default_factory=list)
    conversation_id: Optional[str] = None
    execution_elapsed_seconds: float = 0.0
    execution_started_at: Optional[float] = None
    continuation_stop_reason: Optional[str] = None
    recovery_count: int = 0
    recovery_history: List[Dict[str, Any]] = Field(default_factory=list)
    repair_attempts: int = 0
    max_repair_attempts: int = 2
    iteration_count: int = 0
    tool_call_count: int = 0
    repeated_action_count: int = 0
    last_action_signature: Optional[str] = None
    final_result: Optional[str] = None
    error: Optional[str] = None
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    completed_at: Optional[float] = None

