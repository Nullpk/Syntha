import hashlib
import json
import time
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

class TrainingExample(BaseModel):
    example_id: str
    source_type: str  # claude_code, shared_mcp, direct_teacher, verified_agent
    source_model: str  # claude-3-5-sonnet, gpt-4o, gemini-1.5-pro, nullpk
    source_session: Optional[str] = None
    task_category: str  # tool_use, coding, cad, reasoning, mathematics
    instruction: str
    context: Optional[str] = None
    tool_sequence: List[Dict[str, Any]] = Field(default_factory=list)
    execution_outcome: str  # SUCCESS, FAILED, PARTIAL
    verification_evidence: str
    consent_status: bool = True
    training_eligibility: bool = True
    quality_score: float = 1.0
    content_hash: Optional[str] = None
    created_at: float = Field(default_factory=time.time)

    def compute_hash(self) -> str:
        payload = f"{self.instruction}|{self.task_category}|{json.dumps(self.tool_sequence, sort_keys=True)}"
        return hashlib.sha256(payload.encode()).hexdigest()
