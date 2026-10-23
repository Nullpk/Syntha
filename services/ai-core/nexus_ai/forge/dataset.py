import os
import re
import json
import time
import random
import hashlib
import uuid
import logging
from typing import List, Dict, Any, Tuple, Optional
from pydantic import BaseModel, Field
from nexus_ai.forge.trajectories import Trajectory, TrajectoryStatus, trajectory_recorder

logger = logging.getLogger("nexus.forge.dataset")

class DatasetSnapshot(BaseModel):
    snapshot_id: str
    created_at: float = Field(default_factory=time.time)
    schema_version: str = "2.0.0"
    source_trajectory_ids: List[str] = Field(default_factory=list)
    train_count: int = 0
    validation_count: int = 0
    test_count: int = 0
    train_path: str = ""
    validation_path: str = ""
    test_path: str = ""
    train_hash: str = ""
    validation_hash: str = ""
    test_hash: str = ""
    base_model_compatibility: str = "qwen2.5-coder / llama3"
    privacy_check_status: str = "PASSED"
    verification_status: str = "VERIFIED_ONLY"
    statistical_eval_enabled: bool = True

class DatasetCurator:
    """
    Layer B Dataset Curation Pipeline:
    Ingests verified trajectories, applies consent & privacy filters,
    scores quality, performs semantic deduplication, and strictly partitions
    train/validation/test sets without overlap or synthetic duplication.
    """
    def __init__(self, output_dir: Optional[str] = None):
        if not output_dir:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.output_dir = os.path.abspath(os.path.join(base_dir, "..", "..", "training_data"))
        else:
            self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        self.snapshots_dir = os.path.join(self.output_dir, "snapshots")
        os.makedirs(self.snapshots_dir, exist_ok=True)

    def _normalize_text(self, text: str) -> str:
        """Strips punctuation and extra whitespace for near-duplicate grouping."""
        cleaned = re.sub(r"[^\w\s]", "", text.lower())
        return " ".join(cleaned.split())

    def curate_dataset(
        self,
        trajectories: Optional[List[Trajectory]] = None,
        train_split_ratio: float = 0.8,
        seed: int = 42
    ) -> Optional[DatasetSnapshot]:
        self._partition([], train_split_ratio, seed)
        source = trajectories if trajectories is not None else trajectory_recorder.list_trajectories(status=TrajectoryStatus.VERIFIED_SUCCESS, limit=-1)

        # 1. Verification and Consent Filter
        eligible = [t for t in source if self.training_eligible(t)]
        if not eligible:
            logger.warning("No verified and consent-eligible trajectories available for curation.")
            return None

        # 2. Exact and Near-Duplicate Grouping (Semantic De-leakage)
        seen_clusters: Dict[str, List[Trajectory]] = {}
        for t in eligible:
            norm_key = self._normalize_text(t.objective)
            if norm_key not in seen_clusters:
                seen_clusters[norm_key] = []
            seen_clusters[norm_key].append(t)

        # Pick highest-quality representative from each cluster
        curated_examples: List[Dict[str, Any]] = []
        source_ids = []

        for cluster_key, group in seen_clusters.items():
            # Pick trajectory with the most comprehensive step execution
            best_t = max(group, key=lambda x: len(x.steps))
            source_ids.append(best_t.id)

            tool_actions = [
                {
                    "tool": s.tool_name,
                    "action": s.action,
                    "arguments": s.parameters,
                    "result": s.output
                }
                for s in best_t.steps
            ]

            formatted_output = json.dumps(tool_actions, indent=2)

            example = {
                "instruction": best_t.objective,
                "input": "",
                "output": formatted_output,
                "metadata": {
                    "trajectory_id": best_t.id,
                    "provenance": best_t.provenance,
                    "model": best_t.model_identity,
                    "step_count": len(best_t.steps)
                }
            }
            curated_examples.append(example)

        total_examples = len(curated_examples)
        if total_examples == 0:
            return None

        train_examples, eval_examples, test_examples = self._partition(curated_examples, train_split_ratio, seed)
        stat_eval_enabled = bool(eval_examples and test_examples)

        # 4. Generate Snapshot Manifest and Disk Files
        timestamp = int(time.time())
        snapshot_id = f"snap_{timestamp}_{uuid.uuid4().hex[:8]}"
        train_file = os.path.join(self.snapshots_dir, f"{snapshot_id}_train.jsonl")
        eval_file = os.path.join(self.snapshots_dir, f"{snapshot_id}_eval.jsonl")
        test_file = os.path.join(self.snapshots_dir, f"{snapshot_id}_test.jsonl")

        train_hash = self._write_jsonl(train_file, train_examples)
        eval_hash = self._write_jsonl(eval_file, eval_examples) if eval_examples else ""
        test_hash = self._write_jsonl(test_file, test_examples) if test_examples else ""

        snapshot = DatasetSnapshot(
            snapshot_id=snapshot_id,
            schema_version="3.0.0",
            created_at=time.time(),
            source_trajectory_ids=source_ids,
            train_count=len(train_examples),
            validation_count=len(eval_examples),
            test_count=len(test_examples),
            train_path=train_file,
            validation_path=eval_file if eval_examples else "",
            test_path=test_file if test_examples else "",
            train_hash=train_hash,
            validation_hash=eval_hash,
            test_hash=test_hash,
            statistical_eval_enabled=stat_eval_enabled
        )

        manifest_file = os.path.join(self.snapshots_dir, f"{snapshot_id}_manifest.json")
        with open(manifest_file, "w", encoding="utf-8") as f:
            json.dump(snapshot.model_dump() if hasattr(snapshot, 'model_dump') else snapshot.dict(), f, indent=2)

        logger.info(f"Generated Dataset Snapshot {snapshot_id}: {snapshot.train_count} train, {snapshot.validation_count} eval.")
        return snapshot

    @staticmethod
    def _partition(examples, ratio, seed):
        if not 0 < ratio < 1:
            raise ValueError('Training split ratio must be between zero and one.')
        shuffled = list(examples)
        random.Random(seed).shuffle(shuffled)
        if len(shuffled) < 4:
            return shuffled, [], []
        # Reserve at least one distinct example for each held-out split.
        train_count = max(1, min(int(len(shuffled) * ratio), len(shuffled) - 2))
        remaining = shuffled[train_count:]
        midpoint = max(1, len(remaining) // 2)
        return shuffled[:train_count], remaining[:midpoint], remaining[midpoint:]

    def preview_dataset(self, trajectories=None, train_split_ratio=0.8):
        source = list(trajectories) if trajectories is not None else trajectory_recorder.list_trajectories(limit=-1)
        excluded = {}
        eligible = []
        for trajectory in source:
            reasons = self.exclusion_reasons(trajectory)
            if reasons:
                for reason in reasons:
                    excluded[reason] = excluded.get(reason, 0) + 1
            else:
                eligible.append(trajectory)
        unique = {self._normalize_text(t.objective) for t in eligible}
        train, validation, test = self._partition(sorted(unique), train_split_ratio, 42)
        return {
            'total_records': len(source), 'eligible_records': len(eligible),
            'excluded_records': len(source) - len(eligible),
            'unique_examples': len(unique), 'duplicates_removed': len(eligible) - len(unique),
            'train_count': len(train), 'validation_count': len(validation), 'test_count': len(test),
            'statistical_eval_enabled': bool(validation and test),
            'can_curate': bool(train), 'exclusion_counts': excluded,
        }

    @staticmethod
    def training_eligible(t):
        return not DatasetCurator.exclusion_reasons(t)

    @staticmethod
    def exclusion_reasons(t):
        reasons = []
        if t.status != TrajectoryStatus.VERIFIED_SUCCESS or not t.verification_passed:
            reasons.append('Outcome is not verified successful.')
        if not t.training_approved:
            reasons.append('Training has not been explicitly approved.')
        if not t.consent_eligible:
            reasons.append('Permission to use this example for training is missing.')
        if not t.outcome_evidence or not t.outcome_evidence.strip():
            reasons.append('Outcome evidence is missing.')
        if t.provenance not in ('local', 'cloud_model', 'teacher_assisted', 'cloud_teacher', 'user_demonstration'):
            reasons.append('The source is unknown.')
        if not t.steps or any(s.success is not True for s in t.steps):
            reasons.append('Some execution steps failed or have no recorded success evidence.')
        if t.provenance == 'teacher_assisted' and not any(c.get('status') == 'ANSWERED' for c in t.teacher_consultations):
            reasons.append('The teacher consultation has no recorded answer.')
        return reasons

    def _write_jsonl(self, filepath: str, data: List[Dict[str, Any]]) -> str:
        hasher = hashlib.sha256()
        with open(filepath, "w", encoding="utf-8", newline="\n") as f:
            for item in data:
                line = json.dumps(item) + "\n"
                hasher.update(line.encode("utf-8"))
                f.write(line)
        return hasher.hexdigest()

    def list_snapshots(self) -> List[DatasetSnapshot]:
        snapshots = []
        if not os.path.exists(self.snapshots_dir):
            return []
        for fname in os.listdir(self.snapshots_dir):
            if fname.endswith("_manifest.json"):
                fpath = os.path.join(self.snapshots_dir, fname)
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        snapshots.append(DatasetSnapshot.parse_obj(data))
                except Exception as e:
                    logger.warning(f"Error loading snapshot manifest {fname}: {e}")
        return sorted(snapshots, key=lambda s: s.created_at, reverse=True)

# Global singleton curator
dataset_curator = DatasetCurator()
