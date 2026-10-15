import os
import json
import time
import hashlib
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from .provenance import TrainingExample
from .quality_filter import quality_filter
from .deduplication import deduplicator
from .contamination_detector import contamination_detector

logger = logging.getLogger("nexus.research.data.dataset_builder")

class DatasetSnapshot(BaseModel):
    version: str
    created_at: float = Field(default_factory=time.time)
    total_examples: int
    train_count: int
    validation_count: int
    train_path: str
    validation_path: Optional[str] = None
    manifest_path: str
    sha256_hash: str
    category_counts: Dict[str, int] = Field(default_factory=dict)
    provenance_summary: Dict[str, int] = Field(default_factory=dict)

class DatasetBuilder:
    """
    Curates quality-filtered, deduplicated, and contamination-free dataset snapshots
    ready for SFT, QLoRA, or DPO pipelines.
    """
    def __init__(self, output_dir: Optional[str] = None):
        if output_dir is None:
            output_dir = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "research_store", "datasets")
            )
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    def build_snapshot(
        self,
        raw_examples: List[TrainingExample],
        version_tag: Optional[str] = None,
        train_ratio: float = 0.8
    ) -> DatasetSnapshot:
        # Step 1: Quality filter & secret scrub
        scrubbed = quality_filter.filter_batch(raw_examples)

        # Step 2: Deduplication
        unique = deduplicator.deduplicate(scrubbed)

        # Step 3: Contamination detection
        clean_examples, _ = contamination_detector.check_contamination(unique)

        if not clean_examples:
            raise ValueError("No valid examples remained after quality filtering and deduplication.")

        ver = version_tag or f"ds-v{int(time.time())}"
        ds_dir = os.path.join(self.output_dir, ver)
        os.makedirs(ds_dir, exist_ok=True)

        train_path = os.path.join(ds_dir, "train.jsonl")
        val_path = os.path.join(ds_dir, "val.jsonl")
        manifest_path = os.path.join(ds_dir, "dataset_manifest.json")

        # Split 80/20 train/eval
        total = len(clean_examples)
        if total >= 5:
            split_idx = int(total * train_ratio)
            train_set = clean_examples[:split_idx]
            val_set = clean_examples[split_idx:]
        else:
            # Small dataset: all to train
            train_set = clean_examples
            val_set = []

        # Write train.jsonl in ChatML / OpenAI format
        hasher = hashlib.sha256()
        with open(train_path, "w", encoding="utf-8") as f:
            for ex in train_set:
                rec = self._format_example(ex)
                line = json.dumps(rec)
                f.write(line + "\n")
                hasher.update(line.encode())

        if val_set:
            with open(val_path, "w", encoding="utf-8") as f:
                for ex in val_set:
                    rec = self._format_example(ex)
                    line = json.dumps(rec)
                    f.write(line + "\n")
                    hasher.update(line.encode())

        # Category and provenance breakdown
        cat_counts: Dict[str, int] = {}
        prov_counts: Dict[str, int] = {}
        for ex in clean_examples:
            cat_counts[ex.task_category] = cat_counts.get(ex.task_category, 0) + 1
            prov_counts[ex.source_model] = prov_counts.get(ex.source_model, 0) + 1

        snapshot = DatasetSnapshot(
            version=ver,
            total_examples=total,
            train_count=len(train_set),
            validation_count=len(val_set),
            train_path=train_path,
            validation_path=val_path if val_set else None,
            manifest_path=manifest_path,
            sha256_hash=hasher.hexdigest(),
            category_counts=cat_counts,
            provenance_summary=prov_counts
        )

        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(snapshot.model_dump(), f, indent=2)

        return snapshot

    def _format_example(self, ex: TrainingExample) -> Dict[str, Any]:
        """Formats into standard role-based chat conversation."""
        sys_msg = "You are Nullpk, an autonomous and precise desktop AI assistant capable of executing tools."
        messages = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": ex.instruction}
        ]

        if ex.tool_sequence:
            assistant_content = json.dumps({"tool_calls": ex.tool_sequence}, indent=2)
        else:
            assistant_content = ex.verification_evidence

        messages.append({"role": "assistant", "content": assistant_content})
        return {"messages": messages}

dataset_builder = DatasetBuilder()
