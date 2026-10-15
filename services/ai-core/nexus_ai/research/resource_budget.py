import logging
import psutil
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.research.resource_budget")

class ResourceBudget(BaseModel):
    max_vram_mb: float = 8192.0
    max_system_ram_mb: float = 28672.0
    max_duration_seconds: float = 3600.0  # 1 hour default experiment limit
    max_cloud_spend_usd: float = 0.0      # Zero cloud spend unless explicitly enabled
    idle_only_execution: bool = True
    auto_oom_kill: bool = True

class BudgetGuard:
    """
    Enforces hardware and financial constraints on automated research experimentation.
    """
    def __init__(self, budget: Optional[ResourceBudget] = None):
        self.budget = budget or ResourceBudget()

    def check_feasibility(self, estimated_vram_mb: float, estimated_ram_mb: float) -> tuple[bool, Optional[str]]:
        if estimated_vram_mb > self.budget.max_vram_mb:
            return False, f"Estimated VRAM ({estimated_vram_mb:.1f} MB) exceeds budget of {self.budget.max_vram_mb:.1f} MB"
        
        if estimated_ram_mb > self.budget.max_system_ram_mb:
            return False, f"Estimated RAM ({estimated_ram_mb:.1f} MB) exceeds budget of {self.budget.max_system_ram_mb:.1f} MB"

        return True, None

    def check_runtime_limits(self, elapsed_seconds: float, current_vram_mb: float) -> tuple[bool, Optional[str]]:
        if elapsed_seconds > self.budget.max_duration_seconds:
            return False, f"Experiment duration ({elapsed_seconds:.1f}s) exceeded limit of {self.budget.max_duration_seconds:.1f}s"
        
        if self.budget.auto_oom_kill and current_vram_mb > self.budget.max_vram_mb:
            return False, f"Current VRAM usage ({current_vram_mb:.1f} MB) breached hard limit ({self.budget.max_vram_mb:.1f} MB)"

        return True, None

budget_guard = BudgetGuard()
