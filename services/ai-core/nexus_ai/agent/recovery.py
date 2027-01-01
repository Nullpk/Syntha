import math
import random
import logging
from enum import Enum
from typing import Dict, Any, Optional, Tuple
from nexus_ai.agent.models import Task, TaskStep

logger = logging.getLogger("nexus.agent.recovery")

class ErrorCategory(str, Enum):
    TRANSIENT = "TRANSIENT"               # Network glitch, brief lock -> retry
    TIMEOUT = "TIMEOUT"                   # Process timed out -> retry with higher limit or split
    PERMISSION_DENIED = "PERMISSION_DENIED" # Auth / approval required -> wait for user
    VALIDATION_FAILED = "VALIDATION_FAILED" # Expected file / condition missing -> replan
    PERMANENT = "PERMANENT"               # Syntax error, illegal instruction -> abort or replan

class RecoveryManager:
    def __init__(self, base_delay: float = 1.0, max_delay: float = 30.0):
        self.base_delay = base_delay
        self.max_delay = max_delay

    def categorize_error(self, error_message: str) -> ErrorCategory:
        err_lower = error_message.lower()
        if (
            "approval" in err_lower
            or "permission" in err_lower
            or "unauthorized" in err_lower
            or "access denied" in err_lower
            or "escapes workspace boundary" in err_lower
            or "is on a different drive" in err_lower
        ):
            return ErrorCategory.PERMISSION_DENIED
        if "timed out" in err_lower or "timeout" in err_lower:
            return ErrorCategory.TIMEOUT
        if "connection" in err_lower or "rate limit" in err_lower or "503" in err_lower or "temporary" in err_lower:
            return ErrorCategory.TRANSIENT
        if "verification failed" in err_lower or "not found" in err_lower or "missing" in err_lower:
            return ErrorCategory.VALIDATION_FAILED
        return ErrorCategory.PERMANENT

    def should_retry(self, step: TaskStep, task: Task) -> Tuple[bool, float, ErrorCategory]:
        category = self.categorize_error(step.error or "Unknown error")
        max_retries = task.budget.max_retries_per_step

        if category == ErrorCategory.PERMISSION_DENIED:
            return False, 0.0, category

        if step.retry_count >= max_retries:
            return False, 0.0, category

        if category in (ErrorCategory.TRANSIENT, ErrorCategory.TIMEOUT):
            # Exponential backoff with jitter
            delay = min(self.max_delay, self.base_delay * (2 ** step.retry_count))
            jitter = random.uniform(0.1, 0.5) * delay
            return True, delay + jitter, category

        # A permanent error needs a changed plan from the objective supervisor,
        # not another execution of the same step.
        return False, 0.0, category

    def build_replan_prompt(self, task: Task, failed_step: TaskStep, error_detail: str) -> str:
        return f"""The previous execution step failed:
Step Name: {failed_step.name}
Description: {failed_step.description}
Error Encountered: {error_detail}

Objective: {task.objective}

Please diagnose the root cause of this failure and propose an adjusted, corrected plan or alternative tool approach to achieve the objective."""

# Global singleton recovery manager
recovery_manager = RecoveryManager()
