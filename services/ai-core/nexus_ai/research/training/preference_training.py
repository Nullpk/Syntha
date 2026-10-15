import json
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.research.training.preference")

class PreferencePair(BaseModel):
    pair_id: str
    instruction: str
    context: Optional[str] = None
    chosen_response: str
    rejected_response: str
    distinguishing_feature: str  # correct_tool_call, passing_tests, watertight_mesh
    chosen_source: str           # verified_teacher, verified_agent
    rejected_source: str         # failed_student, unverified_attempt

class PreferenceDatasetManager:
    """
    Manages verified Direct Preference Optimization (DPO) training pairs
    built from real success/failure contrastive traces.
    """
    def __init__(self):
        pass

    def build_preference_pair(
        self,
        pair_id: str,
        instruction: str,
        chosen_tool_calls: List[Dict[str, Any]],
        rejected_tool_calls: List[Dict[str, Any]],
        distinguishing_feature: str = "correct_tool_call"
    ) -> PreferencePair:
        return PreferencePair(
            pair_id=pair_id,
            instruction=instruction,
            chosen_response=json.dumps({"tool_calls": chosen_tool_calls}, indent=2),
            rejected_response=json.dumps({"tool_calls": rejected_tool_calls}, indent=2),
            distinguishing_feature=distinguishing_feature,
            chosen_source="verified_success",
            rejected_source="unverified_or_failed"
        )

    def export_dpo_jsonl(self, pairs: List[PreferencePair], output_path: str):
        with open(output_path, "w", encoding="utf-8") as f:
            for p in pairs:
                rec = {
                    "prompt": p.instruction,
                    "chosen": p.chosen_response,
                    "rejected": p.rejected_response,
                    "metadata": {
                        "feature": p.distinguishing_feature,
                        "pair_id": p.pair_id
                    }
                }
                f.write(json.dumps(rec) + "\n")

preference_manager = PreferenceDatasetManager()
