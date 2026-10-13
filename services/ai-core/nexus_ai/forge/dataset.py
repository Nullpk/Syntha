import os
import json
import hashlib
import time
import logging
from typing import List, Dict, Any, Tuple, Optional
from nexus_ai.forge.trajectories import Trajectory, TrajectoryStatus, trajectory_recorder

logger = logging.getLogger("nexus.forge.dataset")

class DatasetSnapshot(BaseModel if False else object):
    def __init__(
        self,
        snapshot_id: str,
        train_count: int,
        eval_count: int,
        train_path: str,
        eval_path: str,
        sha256_hash: str,
        created_at: float
    ):
        self.snapshot_id = snapshot_id
        self.train_count = train_count
        self.eval_count = eval_count
        self.train_path = train_path
        self.eval_path = eval_path
        self.sha256_hash = sha256_hash
        self.created_at = created_at

class DatasetCurator:
    def __init__(self, output_dir: Optional[str] = None):
        if not output_dir:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.output_dir = os.path.abspath(os.path.join(base_dir, "..", "..", "training_data"))
        else:
            self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    def curate_dataset(
        self,
        trajectories: Optional[List[Trajectory]] = None,
        train_split_ratio: float = 0.8
    ) -> Optional[DatasetSnapshot]:
        source = trajectories or trajectory_recorder.list_trajectories(status=TrajectoryStatus.VERIFIED_SUCCESS)
        
        # 1. Filter only verified & eligible examples
        eligible = [t for t in source if t.verification_passed and t.consent_eligible]
        if not eligible:
            logger.warning("No eligible verified trajectories available for curation.")
            return None

        # 2. Deduplicate by objective hash
        seen_hashes = set()
        deduped: List[Dict[str, Any]] = []

        for t in eligible:
            h = hashlib.sha256(t.objective.strip().lower().encode("utf-8")).hexdigest()
            if h in seen_hashes:
                continue
            seen_hashes.add(h)

            # Format tool steps into serialized instruction output
            formatted_output = json.dumps([
                {
                    "tool": s.tool_name,
                    "action": s.action,
                    "arguments": s.parameters,
                    "result": s.output
                }
                for s in t.steps
            ], indent=2)

            example = {
                "instruction": t.objective,
                "input": "",
                "output": formatted_output,
                "metadata": {
                    "trajectory_id": t.id,
                    "provenance": t.provenance,
                    "model": t.model_identity
                }
            }
            deduped.append(example)

        # 3. Train / validation split
        split_idx = max(1, int(len(deduped) * train_split_ratio))
        train_examples = deduped[:split_idx]
        eval_examples = deduped[split_idx:] if split_idx < len(deduped) else deduped[:1]

        timestamp_str = int(time.time())
        snapshot_id = f"ds_{timestamp_str}"
        train_file = os.path.join(self.output_dir, f"{snapshot_id}_train.jsonl")
        eval_file = os.path.join(self.output_dir, f"{snapshot_id}_eval.jsonl")

        hasher = hashlib.sha256()

        with open(train_file, "w", encoding="utf-8") as f:
            for ex in train_examples:
                line = json.dumps(ex) + "\n"
                f.write(line)
                hasher.update(line.encode("utf-8"))

        with open(eval_file, "w", encoding="utf-8") as f:
            for ex in eval_examples:
                line = json.dumps(ex) + "\n"
                f.write(line)
                hasher.update(line.encode("utf-8"))

        return DatasetSnapshot(
            snapshot_id=snapshot_id,
            train_count=len(train_examples),
            eval_count=len(eval_examples),
            train_path=train_file,
            eval_path=eval_file,
            sha256_hash=hasher.hexdigest(),
            created_at=time.time()
        )

# Global singleton
dataset_curator = DatasetCurator()
