import os
import json
import time
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from nexus_ai.forge.evaluator import EvaluationReport
from nexus_ai.forge.adapter_validator import adapter_validator

logger = logging.getLogger("nexus.forge.promotion")

class PromotionRecord(BaseModel):
    id: str = Field(default_factory=lambda: f"prom_{int(time.time())}")
    model_id: str
    adapter_path: str
    previous_adapter_path: Optional[str] = None
    previous_baseline_model: str
    accuracy_improvement_pct: float
    regression_detected: bool
    status: str # "PROMOTED", "REJECTED", "ROLLED_BACK"
    promoted_at: float = Field(default_factory=time.time)

class ModelPromoter:
    """
    Manages genuine model adapter promotion and rollback.
    Validates physical weights integrity, enforces promotion gates,
    and accurately preserves deployment lineage.
    """
    def __init__(self, state_file: Optional[str] = None):
        if not state_file:
            base = os.path.dirname(os.path.abspath(__file__))
            self.state_file = os.path.abspath(os.path.join(base, "..", "..", "promotion_state.json"))
        else:
            self.state_file = state_file
        self.history: List[PromotionRecord] = []
        self.active_adapter: Optional[str] = None
        self._load_state()

    def _load_state(self):
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.active_adapter = data.get("active_adapter")
                    self.history = [PromotionRecord.parse_obj(r) for r in data.get("history", [])]
            except Exception as e:
                logger.warning(f"Failed to load promotion state: {e}")

    def _save_state(self):
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump({
                    "active_adapter": self.active_adapter,
                    "history": [r.dict() for r in self.history]
                }, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save promotion state: {e}")

    def promote_candidate(
        self,
        evaluation: EvaluationReport,
        adapter_path: str,
        min_improvement_pct: float = 0.0
    ) -> PromotionRecord:
        improvement = evaluation.candidate_accuracy_pct - evaluation.baseline_accuracy_pct

        # 1. Gate Check: Adapter weights integrity
        val_ok, val_msg, _ = adapter_validator.validate_adapter_dir(adapter_path)
        if not val_ok:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                previous_adapter_path=self.active_adapter,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=evaluation.regression_detected,
                status=f"REJECTED: {val_msg}"
            )
            self.history.append(rec)
            self._save_state()
            return rec

        # 2. Gate Check: Regression detected
        if evaluation.regression_detected:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                previous_adapter_path=self.active_adapter,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=True,
                status="REJECTED: Performance regression detected relative to baseline."
            )
            self.history.append(rec)
            self._save_state()
            return rec

        # 3. Gate Check: Minimum accuracy improvement threshold
        if improvement < min_improvement_pct:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                previous_adapter_path=self.active_adapter,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=False,
                status=f"REJECTED: Improvement {improvement}% below required {min_improvement_pct}%."
            )
            self.history.append(rec)
            self._save_state()
            return rec

        # 4. Promote and update live adapter
        prev_adapter = self.active_adapter
        self.active_adapter = adapter_path
        rec = PromotionRecord(
            model_id=evaluation.candidate_model,
            adapter_path=adapter_path,
            previous_adapter_path=prev_adapter,
            previous_baseline_model=evaluation.baseline_model,
            accuracy_improvement_pct=improvement,
            regression_detected=False,
            status="PROMOTED"
        )
        self.history.append(rec)
        self._save_state()
        logger.info(f"Successfully promoted adapter {adapter_path} (Improvement: {improvement}%)")
        return rec

    def rollback(self) -> Optional[PromotionRecord]:
        promoted = [r for r in self.history if r.status == "PROMOTED"]
        if not promoted:
            return None
        latest = promoted[-1]
        latest.status = "ROLLED_BACK"

        # Restore previous deployment adapter path if available
        self.active_adapter = latest.previous_adapter_path
        self._save_state()
        logger.info(f"Rolled back adapter from {latest.adapter_path} to {self.active_adapter or 'base_model'}")
        return latest

# Global singleton promoter
model_promoter = ModelPromoter()
