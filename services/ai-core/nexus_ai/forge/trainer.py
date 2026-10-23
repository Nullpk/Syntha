import os
import time
import uuid
import json
import sqlite3
import asyncio
import logging
from enum import Enum
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

from nexus_ai.forge.training_config import TrainingConfig
from nexus_ai.forge.training_worker import RealTrainingWorker
from nexus_ai.forge.hardware_planner import hardware_planner
from nexus_ai.forge.adapter_validator import adapter_validator

logger = logging.getLogger("nexus.forge.trainer")

class TrainingJobStatus(str, Enum):
    QUEUED = "QUEUED"
    PREFLIGHT = "PREFLIGHT"
    PREPARING_DATASET = "PREPARING_DATASET"
    LOADING_MODEL = "LOADING_MODEL"
    TRAINING = "TRAINING"
    VALIDATING = "VALIDATING"
    SAVING = "SAVING"
    VERIFYING_ARTIFACT = "VERIFYING_ARTIFACT"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLING = "CANCELLING"
    CANCELLED = "CANCELLED"
    INTERRUPTED = "INTERRUPTED"

class TrainingJob(BaseModel):
    id: str = Field(default_factory=lambda: f"train_{uuid.uuid4().hex[:10]}")
    config: TrainingConfig
    status: TrainingJobStatus = TrainingJobStatus.QUEUED
    current_epoch: int = 0
    total_epochs: int = 3
    current_step: int = 0
    total_steps: int = 0
    optimizer_steps: int = 0
    train_loss: Optional[float] = None
    eval_loss: Optional[float] = None
    train_loss_history: List[float] = Field(default_factory=list)
    val_loss_history: List[float] = Field(default_factory=list)
    learning_rate: Optional[float] = None
    vram_allocated_gb: Optional[float] = None
    vram_peak_gb: Optional[float] = None
    trainable_params: Optional[int] = None
    all_params: Optional[int] = None
    adapter_path: Optional[str] = None
    adapter_gguf_path: Optional[str] = None
    artifact_metadata: Dict[str, Any] = Field(default_factory=dict)
    hardware_snapshot: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    created_at: float = Field(default_factory=time.time)
    completed_at: Optional[float] = None

class FineTuningTrainer:
    """
    Persistent Training Manager for Nexus AI.
    Runs genuine QLoRA optimization workers, tracks state in SQLite,
    and safeguards against simulated losses or fabricated weights.
    """
    def __init__(self, db_path: Optional[str] = None):
        if not db_path:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.db_path = os.path.join(base_dir, "..", "..", "nexus_ai_training_jobs.db")
        else:
            self.db_path = db_path
        self._init_db()
        self._active_workers: Dict[str, RealTrainingWorker] = {}
        self._active_tasks: Dict[str, asyncio.Task] = {}

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS training_jobs (
                    id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    current_epoch INTEGER DEFAULT 0,
                    total_epochs INTEGER DEFAULT 0,
                    train_loss REAL,
                    eval_loss REAL,
                    adapter_path TEXT,
                    error TEXT,
                    created_at REAL NOT NULL,
                    completed_at REAL,
                    raw_data TEXT NOT NULL
                )
            """)
            # Recover any previously running jobs as INTERRUPTED upon server start
            cursor.execute("""
                UPDATE training_jobs
                SET status = 'INTERRUPTED', error = 'Process was interrupted by server restart.'
                WHERE status IN ('QUEUED', 'PREFLIGHT', 'PREPARING_DATASET', 'LOADING_MODEL', 'TRAINING', 'VALIDATING', 'SAVING')
            """)
            conn.commit()

    def save_job(self, job: TrainingJob):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO training_jobs (
                    id, status, current_epoch, total_epochs, train_loss,
                    eval_loss, adapter_path, error, created_at, completed_at, raw_data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status=excluded.status,
                    current_epoch=excluded.current_epoch,
                    total_epochs=excluded.total_epochs,
                    train_loss=excluded.train_loss,
                    eval_loss=excluded.eval_loss,
                    adapter_path=excluded.adapter_path,
                    error=excluded.error,
                    completed_at=excluded.completed_at,
                    raw_data=excluded.raw_data
            """, (
                job.id, job.status.value, job.current_epoch, job.total_epochs,
                job.train_loss, job.eval_loss, job.adapter_path, job.error,
                job.created_at, job.completed_at, json.dumps(job.dict(), default=str)
            ))
            conn.commit()

    def get_job(self, job_id: str) -> Optional[TrainingJob]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT raw_data FROM training_jobs WHERE id = ?", (job_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return TrainingJob.parse_raw(row["raw_data"])

    def list_jobs(self, limit: int = 50) -> List[TrainingJob]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT raw_data FROM training_jobs ORDER BY created_at DESC LIMIT ?", (limit,))
            rows = cursor.fetchall()
            return [TrainingJob.parse_raw(r["raw_data"]) for r in rows]

    @staticmethod
    def validate_dataset(config):
        if config.allow_unreviewed_dataset:
            import hashlib
            with open(config.dataset_path, 'rb') as source:
                digest = hashlib.sha256(source.read()).hexdigest()
        else:
            from nexus_ai.forge.lineage import validate_snapshot
            from nexus_ai.forge.dataset import dataset_curator
            from nexus_ai.forge.trajectories import trajectory_recorder
            digest = validate_snapshot(config.snapshot_id, config.dataset_path,
                                       dataset_curator.snapshots_dir, trajectory_recorder)
        if config.dataset_sha256 and config.dataset_sha256 != digest:
            raise ValueError('Dataset changed since the training job was submitted.')
        config.dataset_sha256 = digest
        if config.validation_dataset_path:
            if not config.allow_unreviewed_dataset:
                raise ValueError('Explicit validation paths require the manual dataset route.')
            import hashlib
            with open(config.validation_dataset_path, 'rb') as source:
                validation_digest = hashlib.sha256(source.read()).hexdigest()
            if config.validation_dataset_sha256 and config.validation_dataset_sha256 != validation_digest:
                raise ValueError('Validation dataset changed since submission.')
            config.validation_dataset_sha256 = validation_digest

    async def submit_job(self, config: TrainingConfig) -> TrainingJob:
        self.validate_dataset(config)
        job = TrainingJob(
            config=config,
            total_epochs=config.num_epochs,
            status=TrainingJobStatus.QUEUED
        )
        self.save_job(job)

        t = asyncio.create_task(self._run_job_async(job))
        self._active_tasks[job.id] = t
        return job

    async def cancel_job(self, job_id: str) -> Optional[TrainingJob]:
        job = self.get_job(job_id)
        if not job:
            return None

        job.status = TrainingJobStatus.CANCELLED
        job.completed_at = time.time()
        self.save_job(job)

        if job_id in self._active_workers:
            self._active_workers[job_id].should_cancel = True

        if job_id in self._active_tasks:
            self._active_tasks[job_id].cancel()
            del self._active_tasks[job_id]

        return job

    async def _run_job_async(self, job: TrainingJob):
        # 1. Preflight checks
        job.status = TrainingJobStatus.PREFLIGHT
        self.save_job(job)

        if not os.path.exists(job.config.dataset_path):
            job.status = TrainingJobStatus.FAILED
            job.error = f"Dataset file not found: {job.config.dataset_path}"
            job.completed_at = time.time()
            self.save_job(job)
            return

        try:
            self.validate_dataset(job.config)
        except (ValueError, OSError) as exc:
            job.status, job.error = TrainingJobStatus.FAILED, str(exc)
            job.completed_at = time.time()
            self.save_job(job)
            return

        worker = RealTrainingWorker(job.config)
        self._active_workers[job.id] = worker

        ok, prereq_msg = worker.check_prerequisites()
        if not ok:
            job.status = TrainingJobStatus.FAILED
            job.error = prereq_msg
            job.completed_at = time.time()
            self.save_job(job)
            return

        def handle_progress(update: Dict[str, Any]):
            status_str = update.get("status")
            if status_str and hasattr(TrainingJobStatus, status_str):
                job.status = getattr(TrainingJobStatus, status_str)

            if "epoch" in update:
                job.current_epoch = update["epoch"]
            if "step" in update:
                job.current_step = update["step"]
            if "total_steps" in update:
                job.total_steps = update["total_steps"]
            if "optimizer_steps" in update:
                job.optimizer_steps = update["optimizer_steps"]
            if "train_loss" in update and update["train_loss"] is not None:
                job.train_loss = update["train_loss"]
                job.train_loss_history.append(update["train_loss"])
            if "val_loss" in update and update["val_loss"] is not None:
                job.eval_loss = update["val_loss"]
                job.val_loss_history.append(update["val_loss"])
            if "learning_rate" in update:
                job.learning_rate = update["learning_rate"]
            if "vram_allocated_gb" in update:
                job.vram_allocated_gb = update["vram_allocated_gb"]
            if "vram_peak_gb" in update:
                job.vram_peak_gb = update["vram_peak_gb"]
            if "trainable_params" in update:
                job.trainable_params = update["trainable_params"]
            if "all_params" in update:
                job.all_params = update["all_params"]

            self.save_job(job)

        # 2. Run real training loop in worker thread so event loop remains responsive
        loop = asyncio.get_running_loop()
        try:
            result = await loop.run_in_executor(None, worker.run_training_loop, handle_progress)
            if result.get("status") == "CANCELLED":
                job.status = TrainingJobStatus.CANCELLED
            elif result.get("status") == "COMPLETED":
                job.status = TrainingJobStatus.COMPLETED
                job.artifact_metadata = result.get('metadata', {})
                job.adapter_path = result.get("adapter_dir")
                job.adapter_gguf_path = result.get("adapter_gguf_path")
                job.train_loss = result.get("final_train_loss")
                job.eval_loss = result.get("final_val_loss")
                job.optimizer_steps = result.get("optimizer_steps", job.optimizer_steps)
                job.trainable_params = result.get("trainable_params", job.trainable_params)
            job.completed_at = time.time()
            self.save_job(job)
        except asyncio.CancelledError:
            job.status = TrainingJobStatus.CANCELLED
            job.completed_at = time.time()
            self.save_job(job)
        except Exception as e:
            logger.error(f"Training job {job.id} failed: {e}")
            job.status = TrainingJobStatus.FAILED
            job.error = str(e)
            job.completed_at = time.time()
            self.save_job(job)
        finally:
            self._active_workers.pop(job.id, None)
            self._active_tasks.pop(job.id, None)

# Global singleton trainer
finetuning_trainer = FineTuningTrainer()
