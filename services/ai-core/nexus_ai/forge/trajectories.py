import os
import time
import uuid
import sqlite3
import json
import logging
from enum import Enum
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from nexus_ai.security.audit import audit_logger

logger = logging.getLogger("nexus.forge.trajectories")

class TrajectoryStatus(str, Enum):
    VERIFIED_SUCCESS = "VERIFIED_SUCCESS"
    VERIFIED_FAILURE = "VERIFIED_FAILURE"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    UNVERIFIED = "UNVERIFIED"
    REJECTED = "REJECTED"

class TrajectoryStep(BaseModel):
    step_id: str = Field(default_factory=lambda: f"tstep_{uuid.uuid4().hex[:8]}")
    action: str
    tool_name: Optional[str] = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    output: Optional[Any] = None
    verification_evidence: Optional[str] = None
    duration_ms: float = 0.0
    success: Optional[bool] = None
    error_code: Optional[str] = None

class Trajectory(BaseModel):
    id: str = Field(default_factory=lambda: f"traj_{uuid.uuid4().hex[:12]}")
    task_id: Optional[str] = None
    objective: str
    model_identity: str
    model_version: Optional[str] = None
    provenance: str = "local" # local, cloud_teacher, user_demonstration
    consent_eligible: bool = True
    training_approved: bool = False
    reviewed_at: Optional[float] = None
    outcome_evidence: Optional[str] = None
    teacher_consultations: List[Dict[str, Any]] = Field(default_factory=list)
    status: TrajectoryStatus = TrajectoryStatus.UNVERIFIED
    steps: List[TrajectoryStep] = Field(default_factory=list)
    final_outcome: Optional[str] = None
    verification_passed: bool = False
    artifact_references: List[str] = Field(default_factory=list)
    created_at: float = Field(default_factory=time.time)

class TrajectoryRecorder:
    def __init__(self, db_path: Optional[str] = None):
        if not db_path:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.db_path = os.path.join(base_dir, "..", "..", "nexus_ai_trajectories.db")
        else:
            self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS trajectories (
                    id TEXT PRIMARY KEY,
                    task_id TEXT,
                    objective TEXT NOT NULL,
                    model_identity TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    consent_eligible INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    verification_passed INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    raw_data TEXT NOT NULL
                )
            """)
            conn.commit()

    def _redact_recursive(self, val: Any) -> Any:
        if isinstance(val, str):
            return audit_logger.redact(val)
        elif isinstance(val, dict):
            return {k: self._redact_recursive(v) for k, v in val.items()}
        elif isinstance(val, list):
            return [self._redact_recursive(item) for item in val]
        return val

    def record_trajectory(
        self,
        objective: str,
        model_identity: str,
        steps: List[Dict[str, Any]],
        task_id: Optional[str] = None,
        provenance: str = "local",
        verification_passed: bool = False,
        consent_eligible: bool = False,
        training_approved: bool = False,
        outcome_evidence: Optional[str] = None,
        teacher_consultations: Optional[List[Dict[str, Any]]] = None
    ) -> Trajectory:
        # Determine verified status
        status = TrajectoryStatus.VERIFIED_SUCCESS if verification_passed else TrajectoryStatus.UNVERIFIED

        # Redact sensitive values recursively from step parameters, output, and evidence
        cleaned_steps = []
        for s in steps:
            params = s.get("parameters", {}) or s.get("args") or {}
            clean_params = self._redact_recursive(params)
            raw_output = s.get("output") or s.get("result")
            clean_output = self._redact_recursive(raw_output)
            evidence = s.get("evidence") or s.get("verification_evidence")

            cleaned_steps.append(TrajectoryStep(
                action=s.get("action", "unknown"),
                tool_name=s.get("tool_name") or s.get("tool"),
                parameters=clean_params,
                output=clean_output,
                verification_evidence=audit_logger.redact(evidence) if evidence else None,
                duration_ms=float(s.get("duration_ms", 0.0)),
                success=s.get('success'), error_code=s.get('error_code')
            ))

        traj = Trajectory(
            task_id=task_id,
            objective=audit_logger.redact(objective),
            model_identity=model_identity,
            provenance=provenance,
            consent_eligible=consent_eligible,
            status=status,
            verification_passed=verification_passed,
            steps=cleaned_steps,
            training_approved=training_approved,
            outcome_evidence=self._redact_recursive(outcome_evidence),
            teacher_consultations=self._redact_recursive(teacher_consultations or [])
        )

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO trajectories (
                    id, task_id, objective, model_identity, provenance,
                    consent_eligible, status, verification_passed, created_at, raw_data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                traj.id, traj.task_id, traj.objective, traj.model_identity, traj.provenance,
                1 if traj.consent_eligible else 0, traj.status.value,
                1 if traj.verification_passed else 0, traj.created_at,
                json.dumps(traj.model_dump() if hasattr(traj, 'model_dump') else traj.dict(), default=str)
            ))
            conn.commit()

        logger.info(f"Recorded trajectory {traj.id}: {traj.status.value}")
        return traj

    def save_trajectory(self, traj: Trajectory):
        """Persist an explicit review without creating a duplicate record."""
        with self._get_connection() as conn:
            updated = conn.execute('UPDATE trajectories SET status=?, verification_passed=?, consent_eligible=?, raw_data=? WHERE id=?',
                (traj.status.value, int(traj.verification_passed), int(traj.consent_eligible),
                 json.dumps(self._redact_recursive(traj.model_dump()), default=str), traj.id))
            if updated.rowcount != 1:
                raise ValueError('Trajectory not found')

    def list_trajectories(self, status: Optional[TrajectoryStatus] = None, limit: int = 100) -> List[Trajectory]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if status:
                cursor.execute("SELECT raw_data FROM trajectories WHERE status = ? ORDER BY created_at DESC LIMIT ?", (status.value, limit))
            else:
                cursor.execute("SELECT raw_data FROM trajectories ORDER BY created_at DESC LIMIT ?", (limit,))
            rows = cursor.fetchall()
            return [Trajectory.model_validate_json(r["raw_data"]) if hasattr(Trajectory, 'model_validate_json') else Trajectory.parse_raw(r["raw_data"]) for r in rows]

    def get_trajectory(self, traj_id: str) -> Optional[Trajectory]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT raw_data FROM trajectories WHERE id = ?", (traj_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return Trajectory.model_validate_json(row["raw_data"]) if hasattr(Trajectory, 'model_validate_json') else Trajectory.parse_raw(row["raw_data"])

# Global singleton recorder
trajectory_recorder = TrajectoryRecorder()
