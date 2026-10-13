import os
import json
import time
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from nexus_ai.forge.evaluator import EvaluationReport

logger = logging.getLogger("nexus.forge.promotion")

class PromotionStatus(str):
    PROMOTED = "PROMOTED"
    REJECTED = "REJECTED"
    ROLLED_BACK = "ROLLED_BACK"

class PromotionRecord(BaseModel):
    id: str = Field(default_factory=lambda: f"prom_{int(time.time())}")
    model_id: str
    adapter_path: str
    previous_baseline_model: str
    accuracy_improvement_pct: float
    regression_detected: bool
    status: str
    promoted_at: float = Field(default_factory=time.time)

class ModelPromoter:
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

        # Check promotion gates
        if evaluation.regression_detected:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=True,
                status="REJECTED"
            )
            self.history.append(rec)
            self._save_state()
            return rec

        if improvement < min_improvement_pct:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=False,
                status="REJECTED"
            )
            self.history.append(rec)
            self._save_state()
            return rec

        # Promote
        self.active_adapter = adapter_path
        rec = PromotionRecord(
            model_id=evaluation.candidate_model,
            adapter_path=adapter_path,
            previous_baseline_model=evaluation.baseline_model,
            accuracy_improvement_pct=improvement,
            regression_detected=False,
            status="PROMOTED"
        )
        self.history.append(rec)
        self._save_state()
        logger.info(f"Promoted adapter {adapter_path} (Improvement: {improvement}%)")
        return rec

    def rollback(self) -> Optional[PromotionRecord]:
        promoted = [r for r in self.history if r.status == "PROMOTED"]
        if not promoted:
            return None
        latest = promoted[-1]
        latest.status = "ROLLED_BACK"
        self.active_adapter = None
        self._save_state()
        logger.info(f"Rolled back model adapter from {latest.adapter_path}")
        return latest

# Global singleton
model_promoter = ModelPromoter()
