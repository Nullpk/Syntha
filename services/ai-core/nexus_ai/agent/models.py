import time
import uuid
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict

from nexus_ai.tools.schemas import ToolInvocation, ToolResult
from nexus_ai.security.policy import ExecutionPolicy, AgentExecutionMode

TaskExecutionMode = AgentExecutionMode

class TaskStatus(str, Enum):
    CREATED = "CREATED"
    PLANNING = "PLANNING"
    READY = "READY"
    RUNNING = "RUNNING"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    WAITING_FOR_RESOURCE = "WAITING_FOR_RESOURCE"
    RETRYING = "RETRYING"
    RECOVERING = "RECOVERING"
    PAUSED = "PAUSED"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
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

class TaskBudget(BaseModel):
    max_steps: int = 30
    max_cost_usd: float = 5.0
    max_time_seconds: int = 1800 # 30 mins
    max_retries_per_step: int = 3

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
    steps: List[TaskStep] = Field(default_factory=list)
    current_step_index: int = 0
    active_specialist: str = "general"
    selected_model: str = "nullpk"
    artifacts: List[Artifact] = Field(default_factory=list)
    pending_approvals: List[ApprovalRequest] = Field(default_factory=list)
    error: Optional[str] = None
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    completed_at: Optional[float] = None
