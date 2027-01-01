import os
import sqlite3
import json
import logging
from typing import List, Optional, Dict, Any
from nexus_ai.agent.models import (
    Task, TaskStatus, TaskStep, TaskStepStatus, Checkpoint,
    Artifact, ApprovalRequest, AgentEvent
)

logger = logging.getLogger("nexus.agent.checkpoints")

class CheckpointManager:
    def __init__(self, db_path: Optional[str] = None):
        if not db_path:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.db_path = os.path.join(base_dir, "..", "..", "nexus_ai_tasks.db")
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
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    objective TEXT NOT NULL,
                    workspace_root TEXT,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    current_step_index INTEGER DEFAULT 0,
                    selected_model TEXT,
                    active_specialist TEXT,
                    error TEXT,
                    created_at REAL,
                    updated_at REAL,
                    completed_at REAL,
                    raw_data TEXT NOT NULL
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS checkpoints (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    step_index INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    snapshot TEXT NOT NULL,
                    created_at REAL,
                    FOREIGN KEY(task_id) REFERENCES tasks(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    step_id TEXT,
                    permission_tier TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at REAL,
                    resolved_at REAL,
                    resolver_note TEXT,
                    raw_data TEXT NOT NULL,
                    FOREIGN KEY(task_id) REFERENCES tasks(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS artifacts (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    step_id TEXT,
                    name TEXT NOT NULL,
                    path TEXT NOT NULL,
                    mime_type TEXT,
                    size_bytes INTEGER,
                    hash_sha256 TEXT,
                    created_at REAL,
                    FOREIGN KEY(task_id) REFERENCES tasks(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS agent_events (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    timestamp REAL,
                    FOREIGN KEY(task_id) REFERENCES tasks(id)
                )
            """)
            conn.commit()

    def _serialize_task(self, task: Task) -> str:
        data = task.model_dump() if hasattr(task, 'model_dump') else task.dict()
        pol = getattr(task, "policy", None)
        if pol:
            data["policy"] = {
                "has_explicit_workspaces": getattr(pol, "has_explicit_workspaces", False),
                "allowed_workspaces": getattr(pol, "allowed_workspaces", []),
                "auto_approve_tiers": [t.value if hasattr(t, "value") else str(t) for t in getattr(pol, "auto_approve_tiers", [])]
            }
        return json.dumps(data, default=str)

    def _deserialize_task(self, raw_json: str) -> Task:
        data = json.loads(raw_json)
        pol_data = data.get("policy")
        if isinstance(pol_data, dict):
            from nexus_ai.security.policy import ExecutionPolicy, ActionTier
            tiers = [ActionTier.from_str(t) for t in pol_data.get("auto_approve_tiers", [])]
            explicit_ws = pol_data.get("allowed_workspaces") if pol_data.get("has_explicit_workspaces", False) else None
            data["policy"] = ExecutionPolicy(
                allowed_workspaces=explicit_ws,
                auto_approve_tiers=tiers
            )
        return Task.model_validate(data) if hasattr(Task, 'model_validate') else Task.parse_obj(data)

    def save_task(self, task: Task):
        raw_json = self._serialize_task(task)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO tasks (
                    id, objective, workspace_root, mode, status,
                    current_step_index, selected_model, active_specialist,
                    error, created_at, updated_at, completed_at, raw_data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    objective=excluded.objective,
                    workspace_root=excluded.workspace_root,
                    mode=excluded.mode,
                    status=excluded.status,
                    current_step_index=excluded.current_step_index,
                    selected_model=excluded.selected_model,
                    active_specialist=excluded.active_specialist,
                    error=excluded.error,
                    updated_at=excluded.updated_at,
                    completed_at=excluded.completed_at,
                    raw_data=excluded.raw_data
            """, (
                task.id, task.objective, task.workspace_root,
                task.mode.value if hasattr(task.mode, 'value') else str(task.mode),
                task.status.value if hasattr(task.status, 'value') else str(task.status),
                task.current_step_index, task.selected_model, task.active_specialist,
                task.error, task.created_at, task.updated_at, task.completed_at,
                raw_json
            ))
            conn.commit()

    def get_task(self, task_id: str) -> Optional[Task]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT raw_data FROM tasks WHERE id = ?", (task_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return self._deserialize_task(row["raw_data"])

    def list_tasks(self, limit: int = 50) -> List[Task]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT raw_data FROM tasks ORDER BY updated_at DESC LIMIT ?", (limit,))
            rows = cursor.fetchall()
            return [self._deserialize_task(r["raw_data"]) for r in rows]

    def create_checkpoint(self, task: Task) -> Checkpoint:
        snapshot_dict = json.loads(self._serialize_task(task))
        ckpt = Checkpoint(
            task_id=task.id,
            step_index=task.current_step_index,
            status=task.status,
            snapshot=snapshot_dict
        )
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO checkpoints (id, task_id, step_index, status, snapshot, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                ckpt.id, ckpt.task_id, ckpt.step_index,
                ckpt.status.value if hasattr(ckpt.status, 'value') else str(ckpt.status),
                json.dumps(ckpt.snapshot, default=str), ckpt.created_at
            ))
            conn.commit()
        return ckpt

    def get_latest_checkpoint(self, task_id: str) -> Optional[Checkpoint]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, task_id, step_index, status, snapshot, created_at
                FROM checkpoints WHERE task_id = ? ORDER BY created_at DESC LIMIT 1
            """, (task_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return Checkpoint(
                id=row["id"],
                task_id=row["task_id"],
                step_index=row["step_index"],
                status=TaskStatus(row["status"]),
                snapshot=json.loads(row["snapshot"]),
                created_at=row["created_at"]
            )

    def save_approval(self, approval: ApprovalRequest):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO approvals (
                    id, task_id, step_id, permission_tier, description,
                    status, created_at, resolved_at, resolver_note, raw_data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status=excluded.status,
                    resolved_at=excluded.resolved_at,
                    resolver_note=excluded.resolver_note,
                    raw_data=excluded.raw_data
            """, (
                approval.id, approval.task_id, approval.step_id,
                approval.permission_tier, approval.description,
                approval.status, approval.created_at, approval.resolved_at,
                approval.resolver_note, json.dumps(approval.model_dump() if hasattr(approval, 'model_dump') else approval.dict())
            ))
            conn.commit()

    def get_approval(self, approval_id: str) -> Optional[ApprovalRequest]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT raw_data FROM approvals WHERE id = ?", (approval_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return ApprovalRequest.parse_raw(row["raw_data"])

    def get_pending_approvals(self, task_id: Optional[str] = None) -> List[ApprovalRequest]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if task_id:
                cursor.execute("SELECT raw_data FROM approvals WHERE status = 'PENDING' AND task_id = ?", (task_id,))
            else:
                cursor.execute("SELECT raw_data FROM approvals WHERE status = 'PENDING' ORDER BY created_at DESC")
            rows = cursor.fetchall()
            return [ApprovalRequest.parse_raw(r["raw_data"]) for r in rows]

    def record_event(self, event: AgentEvent):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO agent_events (id, task_id, event_type, payload, timestamp)
                VALUES (?, ?, ?, ?, ?)
            """, (
                event.id, event.task_id, event.event_type,
                json.dumps(event.payload), event.timestamp
            ))
            conn.commit()

    def recover_interrupted_tasks(self) -> List[Task]:
        """
        On system startup, reconcile any tasks that were running when the process terminated.
        Transitions active non-terminal tasks to INTERRUPTED / PAUSED to avoid re-executing side effects blindly.
        """
        interrupted = []
        active_statuses = ("RUNNING", "EXECUTING_TOOL", "PLANNING", "REPLANNING", "VERIFYING", "RETRYING")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(f"SELECT raw_data FROM tasks WHERE status IN ({','.join(['?']*len(active_statuses))})", active_statuses)
            rows = cursor.fetchall()
            for r in rows:
                try:
                    task = self._deserialize_task(r["raw_data"])
                    task.status = TaskStatus.INTERRUPTED
                    task.error = "Execution was interrupted by process restart. Ready to resume safely."
                    self.save_task(task)
                    self.create_checkpoint(task)
                    interrupted.append(task)
                except Exception as e:
                    logger.error(f"Failed to recover task row: {e}")
        return interrupted

# Global singleton
checkpoint_manager = CheckpointManager()
