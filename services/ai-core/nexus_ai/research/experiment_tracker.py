import os
import json
import time
import hashlib
import logging
from typing import Dict, Any, List, Optional
from enum import Enum
from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.research.experiment_tracker")

class ExperimentStatus(str, Enum):
    SCHEDULED = "scheduled"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"

class ExperimentRecord(BaseModel):
    experiment_id: str
    hypothesis_id: Optional[str] = None
    model_id: str
    dataset_version: str
    hyperparameters: Dict[str, Any] = Field(default_factory=dict)
    hardware_snapshot: Dict[str, Any] = Field(default_factory=dict)
    status: ExperimentStatus = ExperimentStatus.SCHEDULED
    start_time: float = Field(default_factory=time.time)
    end_time: Optional[float] = None
    duration_seconds: Optional[float] = None
    training_loss_history: List[float] = Field(default_factory=list)
    final_loss: Optional[float] = None
    baseline_metrics: Dict[str, float] = Field(default_factory=dict)
    candidate_metrics: Dict[str, float] = Field(default_factory=dict)
    regression_detected: bool = False
    manifest_hash: Optional[str] = None
    git_commit: Optional[str] = None
    error_message: Optional[str] = None

class ExperimentTracker:
    """
    Maintains immutable, reproducible records of all machine learning training
    and evaluation experiments.
    """
    def __init__(self, log_dir: Optional[str] = None):
        if log_dir is None:
            log_dir = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "research_store", "experiments")
            )
        self.log_dir = log_dir
        os.makedirs(self.log_dir, exist_ok=True)
        self.index_file = os.path.join(self.log_dir, "experiments_index.json")
        self._experiments: Dict[str, ExperimentRecord] = {}
        self._load_index()

    def _load_index(self):
        if os.path.exists(self.index_file):
            try:
                with open(self.index_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for item in data.get("experiments", []):
                        rec = ExperimentRecord(**item)
                        self._experiments[rec.experiment_id] = rec
            except Exception as e:
                logger.error(f"Failed to load experiment tracker index: {e}")

    def _save_index(self):
        try:
            with open(self.index_file, "w", encoding="utf-8") as f:
                json.dump(
                    {"experiments": [e.model_dump() for e in self._experiments.values()]},
                    f,
                    indent=2
                )
        except Exception as e:
            logger.error(f"Failed to persist experiment index: {e}")

    def start_experiment(
        self,
        model_id: str,
        dataset_version: str,
        hyperparameters: Dict[str, Any],
        hypothesis_id: Optional[str] = None,
        hardware_snapshot: Optional[Dict[str, Any]] = None
    ) -> ExperimentRecord:
        eid = f"exp-{int(time.time())}"
        rec = ExperimentRecord(
            experiment_id=eid,
            hypothesis_id=hypothesis_id,
            model_id=model_id,
            dataset_version=dataset_version,
            hyperparameters=hyperparameters,
            hardware_snapshot=hardware_snapshot or {},
            status=ExperimentStatus.RUNNING,
            start_time=time.time()
        )
        self._experiments[eid] = rec
        self._save_index()
        return rec

    def record_progress(self, experiment_id: str, loss: float):
        rec = self._experiments.get(experiment_id)
        if rec:
            rec.training_loss_history.append(loss)
            rec.final_loss = loss
            self._save_index()

    def complete_experiment(
        self,
        experiment_id: str,
        candidate_metrics: Dict[str, float],
        baseline_metrics: Optional[Dict[str, float]] = None,
        regression_detected: bool = False
    ) -> Optional[ExperimentRecord]:
        rec = self._experiments.get(experiment_id)
        if not rec:
            return None

        rec.end_time = time.time()
        rec.duration_seconds = round(rec.end_time - rec.start_time, 2)
        rec.candidate_metrics = candidate_metrics
        if baseline_metrics:
            rec.baseline_metrics = baseline_metrics
        rec.regression_detected = regression_detected
        rec.status = ExperimentStatus.COMPLETED

        # Generate cryptographic manifest hash
        manifest_str = json.dumps(rec.model_dump(exclude={"manifest_hash"}), sort_keys=True)
        rec.manifest_hash = hashlib.sha256(manifest_str.encode()).hexdigest()

        self._save_index()
        return rec

    def fail_experiment(self, experiment_id: str, error_message: str):
        rec = self._experiments.get(experiment_id)
        if rec:
            rec.end_time = time.time()
            rec.duration_seconds = round(rec.end_time - rec.start_time, 2)
            rec.status = ExperimentStatus.FAILED
            rec.error_message = error_message
            self._save_index()

    def list_experiments(self) -> List[ExperimentRecord]:
        return list(self._experiments.values())

    def get_experiment(self, eid: str) -> Optional[ExperimentRecord]:
        return self._experiments.get(eid)

experiment_tracker = ExperimentTracker()
