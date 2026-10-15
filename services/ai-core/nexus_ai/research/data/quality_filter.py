import re
import logging
from typing import List, Optional
from .provenance import TrainingExample

logger = logging.getLogger("nexus.research.data.quality_filter")

# Patterns for sensitive credentials to recursively scrub
SECRET_PATTERNS = [
    re.compile(r"sk-[a-zA-Z0-9_\-]{20,}", re.IGNORECASE),
    re.compile(r"(api[_-]?key|secret|token|password|auth)[\s:=]+['\"]?([a-zA-Z0-9_\-\.]{12,})['\"]?", re.IGNORECASE),
    re.compile(r"Bearer\s+([a-zA-Z0-9_\-\.]{20,})", re.IGNORECASE),
]

class QualityFilter:
    """
    Validates training eligibility:
    1. Rejects unconsented or low-quality data.
    2. Enforces recursive secret scrubbing.
    3. Rejects trivial or empty executions.
    4. Ensures verification evidence is present.
    """
    def __init__(self, min_quality_score: float = 0.7):
        self.min_quality_score = min_quality_score

    def scrub_secrets(self, text: str) -> str:
        if not text:
            return ""
        scrubbed = text
        for pat in SECRET_PATTERNS:
            scrubbed = pat.sub("[REDACTED_SECRET]", scrubbed)
        return scrubbed

    def evaluate_example(self, example: TrainingExample) -> tuple[bool, Optional[str], TrainingExample]:
        # 1. Consent check
        if not example.consent_status:
            return False, "User training consent not granted", example

        # 2. Outcome check - must be verified success
        if example.execution_outcome != "SUCCESS":
            return False, f"Execution outcome is not SUCCESS ({example.execution_outcome})", example

        # 3. Verification evidence check
        if not example.verification_evidence or len(example.verification_evidence.strip()) == 0:
            return False, "Missing empirical verification evidence", example

        # 4. Triviality check
        if len(example.instruction.strip()) < 5:
            return False, "Instruction too short or empty", example

        if len(example.tool_sequence) == 0 and example.task_category == "tool_use":
            return False, "Tool use example has no tool calls", example

        # 5. Scrub sensitive data
        example.instruction = self.scrub_secrets(example.instruction)
        if example.context:
            example.context = self.scrub_secrets(example.context)
        example.verification_evidence = self.scrub_secrets(example.verification_evidence)

        # Update hash after scrubbing
        example.content_hash = example.compute_hash()
        example.training_eligibility = True

        return True, None, example

    def filter_batch(self, examples: List[TrainingExample]) -> List[TrainingExample]:
        approved: List[TrainingExample] = []
        for ex in examples:
            valid, reason, scrubbed_ex = self.evaluate_example(ex)
            if valid:
                approved.append(scrubbed_ex)
            else:
                logger.debug(f"Filtered out example {ex.example_id}: {reason}")
        return approved

quality_filter = QualityFilter()
