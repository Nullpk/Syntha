"""
Syntha Persistent Auto-Learning Controller (Phase 5 + DPO & Curriculum Intelligence)

Coordinates continuous self-training for Nullpk under strict safety & evidence gates:
  COLLECTING -> ELIGIBLE -> CURATING -> TRAINING -> EVALUATING -> STAGED / PROMOTED / REJECTED / BLOCKED

Features:
- Duplicate-snapshot guard (SHA-256 fingerprint of eligible trajectory IDs)
- Cooldown & active-inference guard (never starves running agent tasks)
- Automatic DPO preference pair extraction (VERIFIED_SUCCESS vs failed/unverified trajectories)
- Failure-driven Curriculum Gap Analyzer (identifies what Nullpk needs to learn next)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from nexus_ai.forge.dataset import dataset_curator
from nexus_ai.forge.skill_compiler import skill_registry
from nexus_ai.forge.trajectories import Trajectory, TrajectoryStatus, trajectory_recorder

logger = logging.getLogger("nexus.forge.auto_trainer")


class AutoTrainState(str, Enum):
    COLLECTING = "COLLECTING"
    ELIGIBLE = "ELIGIBLE"
    CURATING = "CURATING"
    TRAINING = "TRAINING"
    EVALUATING = "EVALUATING"
    STAGED = "STAGED"
    PROMOTED = "PROMOTED"
    REJECTED = "REJECTED"
    BLOCKED = "BLOCKED"


class AutoTrainPolicy(BaseModel):
    min_eligible_trajectories: int = 5
    min_new_trajectories: int = 3
    cooldown_seconds: int = 1800
    require_idle_runtime: bool = True
    auto_compile_dpo_pairs: bool = True
    base_model: str = "unsloth/Qwen2.5-3B-Instruct-bnb-4bit"


class AutoTrainRecord(BaseModel):
    state: AutoTrainState = AutoTrainState.COLLECTING
    policy: AutoTrainPolicy = Field(default_factory=AutoTrainPolicy)
    last_checked_at: float = 0.0
    last_trained_at: float = 0.0
    last_trained_fingerprint: Optional[str] = None
    last_snapshot_id: Optional[str] = None
    last_dpo_path: Optional[str] = None
    last_dpo_count: int = 0
    last_job_id: Optional[str] = None
    trained_trajectory_ids: List[str] = Field(default_factory=list)
    history: List[Dict[str, Any]] = Field(default_factory=list)


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", (text or "").lower()))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class AutoLearningController:
    def __init__(self, state_dir: Optional[str] = None):
        if state_dir:
            self.state_dir = state_dir
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.state_dir = os.path.abspath(os.path.join(base_dir, "..", "..", "training_data"))
        os.makedirs(self.state_dir, exist_ok=True)
        self.state_path = os.path.join(self.state_dir, "auto_trainer_state.json")
        self.record = self._load_state()

    def _load_state(self) -> AutoTrainRecord:
        if os.path.exists(self.state_path):
            try:
                with open(self.state_path, "r", encoding="utf-8") as f:
                    return AutoTrainRecord.model_validate(json.load(f))
            except Exception as exc:
                logger.warning("Failed to load auto_trainer_state.json; starting fresh: %s", exc)
        return AutoTrainRecord()

    def _save_state(self) -> None:
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.record.model_dump(mode="json"), f, indent=2)
        os.replace(tmp, self.state_path)

    def update_policy(self, updates: Dict[str, Any]) -> AutoTrainPolicy:
        merged = self.record.policy.model_dump()
        for k, v in updates.items():
            if k in merged and v is not None:
                merged[k] = v
        self.record.policy = AutoTrainPolicy.model_validate(merged)
        self._save_state()
        return self.record.policy

    def _compute_fingerprint(self, traj_ids: List[str]) -> str:
        payload = "\n".join(sorted(set(traj_ids))).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def _has_active_agent_tasks(self) -> bool:
        try:
            from nexus_ai.agent.runtime import agent_runtime
            active = agent_runtime.checkpoints.list_active_tasks()
            return len(active) > 0
        except Exception:
            return False

    def extract_dpo_pairs(
        self,
        trajectories: Optional[List[Trajectory]] = None,
        min_similarity: float = 0.25,
    ) -> List[Dict[str, Any]]:
        """
        Build real DPO preference pairs (prompt, chosen, rejected) from:
        1. VERIFIED_SUCCESS trajectories paired with failed/unverified trajectories on similar objectives.
        2. Step-level self-repair pairs within a verified trajectory where a failed step preceded a successful one.
        """
        all_trajs = trajectories if trajectories is not None else trajectory_recorder.list_trajectories(limit=500)
        verified = [t for t in all_trajs if dataset_curator.training_eligible(t)]
        failed = [
            t for t in all_trajs
            if (not t.verification_passed) or t.status != TrajectoryStatus.VERIFIED_SUCCESS
        ]

        pairs: List[Dict[str, Any]] = []
        seen_keys: set[str] = set()

        # 1. Cross-trajectory success vs failure pairs
        for win in verified:
            win_tokens = _tokenize(win.objective)
            best_loss: Optional[Trajectory] = None
            best_sim = 0.0
            for lose in failed:
                sim = _jaccard(win_tokens, _tokenize(lose.objective))
                if sim >= min_similarity and sim > best_sim:
                    best_sim = sim
                    best_loss = lose
            if best_loss is not None:
                key = f"{win.id}:{best_loss.id}"
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                chosen_steps = [
                    {"tool": s.tool_name, "action": s.action, "arguments": s.parameters}
                    for s in win.steps if s.success
                ]
                rejected_steps = [
                    {"tool": s.tool_name, "action": s.action, "arguments": s.parameters, "error": s.output}
                    for s in best_loss.steps
                ]
                if chosen_steps:
                    pairs.append({
                        "prompt": win.objective,
                        "chosen": json.dumps(chosen_steps, indent=2),
                        "rejected": json.dumps(rejected_steps, indent=2) if rejected_steps else "Task failed without verified execution.",
                        "similarity": round(best_sim, 3),
                        "source": "cross_trajectory",
                        "chosen_trajectory_id": win.id,
                        "rejected_trajectory_id": best_loss.id,
                    })

        # 2. Intra-trajectory step repair pairs (failed step -> recovered step)
        verified_repaired = [
            t for t in all_trajs
            if t.verification_passed and t.status == TrajectoryStatus.VERIFIED_SUCCESS and t.consent_eligible
        ]
        for win in verified_repaired:
            failed_steps = [s for s in win.steps if not s.success]
            ok_steps = [s for s in win.steps if s.success]
            if failed_steps and ok_steps:
                key = f"repair:{win.id}"
                if key not in seen_keys:
                    seen_keys.add(key)
                    pairs.append({
                        "prompt": win.objective,
                        "chosen": json.dumps([{"tool": s.tool_name, "action": s.action, "arguments": s.parameters} for s in ok_steps], indent=2),
                        "rejected": json.dumps([{"tool": s.tool_name, "action": s.action, "arguments": s.parameters} for s in failed_steps], indent=2),
                        "similarity": 1.0,
                        "source": "intra_trajectory_repair",
                        "chosen_trajectory_id": win.id,
                        "rejected_trajectory_id": win.id,
                    })

        return pairs

    def propose_curriculum(self, limit: int = 8) -> Dict[str, Any]:
        """
        Analyze failed/unverified trajectories and active skills to recommend
        the highest-leverage tasks to teach Nullpk next.
        """
        all_trajs = trajectory_recorder.list_trajectories(limit=300)
        verified = [t for t in all_trajs if t.verification_passed]
        failed = [t for t in all_trajs if not t.verification_passed]
        skills = skill_registry.list_skills(reload=True)

        # Group repeated failures by normalized objective
        failure_clusters: Dict[str, Dict[str, Any]] = {}
        for t in failed:
            norm = " ".join(re.findall(r"[a-z0-9]+", (t.objective or "").lower()))[:80]
            if not norm:
                continue
            entry = failure_clusters.setdefault(
                norm,
                {"objective": t.objective, "failure_count": 0, "models": set(), "sample_trajectory_id": t.id},
            )
            entry["failure_count"] += 1
            entry["models"].add(t.model_identity)

        ranked_gaps = sorted(
            failure_clusters.values(),
            key=lambda x: -x["failure_count"],
        )[:limit]

        recommendations = [
            {
                "objective": g["objective"],
                "failure_count": g["failure_count"],
                "models": sorted(g["models"]),
                "sample_trajectory_id": g["sample_trajectory_id"],
                "suggested_action": "Execute with frontier teacher (Antigravity/Claude/Gemini), physically verify outcome, and record via nexus_record_trajectory(compile_skill=true).",
            }
            for g in ranked_gaps
        ]

        return {
            "total_trajectories": len(all_trajs),
            "verified_count": len(verified),
            "failed_or_unverified_count": len(failed),
            "active_skills_count": len(skills),
            "priority_learning_gaps": recommendations,
        }

    def evaluate_readiness(self, force: bool = False) -> Dict[str, Any]:
        """Check whether Syntha is eligible to trigger an automated self-training cycle."""
        now = time.time()
        self.record.last_checked_at = now
        policy = self.record.policy

        all_trajs = trajectory_recorder.list_trajectories(limit=500)
        eligible = [t for t in all_trajs if dataset_curator.training_eligible(t)]
        eligible_ids = [t.id for t in eligible]
        trained_set = set(self.record.trained_trajectory_ids)
        new_eligible = [t for t in eligible if t.id not in trained_set]
        fingerprint = self._compute_fingerprint(eligible_ids) if eligible_ids else None
        dpo_pairs = self.extract_dpo_pairs(all_trajs) if policy.auto_compile_dpo_pairs else []
        skills = skill_registry.list_skills(reload=True)

        blocking_reasons: List[str] = []
        if len(eligible) < policy.min_eligible_trajectories:
            blocking_reasons.append(
                f"Need at least {policy.min_eligible_trajectories} eligible verified trajectories (currently {len(eligible)})."
            )
        if not force and len(new_eligible) < policy.min_new_trajectories:
            blocking_reasons.append(
                f"Need at least {policy.min_new_trajectories} new eligible trajectories since last run (currently {len(new_eligible)})."
            )
        if not force and fingerprint and fingerprint == self.record.last_trained_fingerprint:
            blocking_reasons.append("Duplicate snapshot guard: eligible trajectory set is identical to the last trained snapshot.")
        if not force and self.record.last_trained_at > 0:
            remaining = policy.cooldown_seconds - (now - self.record.last_trained_at)
            if remaining > 0:
                blocking_reasons.append(f"Cooldown active ({int(remaining)}s remaining).")
        if policy.require_idle_runtime and self._has_active_agent_tasks():
            blocking_reasons.append("Active agent tasks are running; deferring GPU training until runtime is idle.")

        is_eligible = len(blocking_reasons) == 0
        self.record.state = AutoTrainState.ELIGIBLE if is_eligible else AutoTrainState.COLLECTING
        self._save_state()

        return {
            "state": self.record.state.value,
            "ready_to_train": is_eligible,
            "eligible_trajectories": len(eligible),
            "new_eligible_trajectories": len(new_eligible),
            "dpo_pairs_available": len(dpo_pairs),
            "active_skills": len(skills),
            "dataset_fingerprint": fingerprint,
            "last_trained_fingerprint": self.record.last_trained_fingerprint,
            "last_snapshot_id": self.record.last_snapshot_id,
            "last_job_id": self.record.last_job_id,
            "blocking_reasons": blocking_reasons,
            "policy": policy.model_dump(),
        }

    def run_cycle(self, force: bool = False, dry_run: bool = False) -> Dict[str, Any]:
        """
        Execute a bounded self-training cycle:
        1. Check readiness & guards
        2. Curate immutable SFT dataset snapshot + DPO preference pairs
        3. Unless dry_run=True, submit QLoRA job to FinetuningTrainer
        """
        readiness = self.evaluate_readiness(force=force)
        if not readiness["ready_to_train"] and not force:
            return {"status": "skipped", "readiness": readiness}

        self.record.state = AutoTrainState.CURATING
        self._save_state()

        all_trajs = trajectory_recorder.list_trajectories(limit=500)
        eligible = [t for t in all_trajs if dataset_curator.training_eligible(t)]
        if not eligible:
            self.record.state = AutoTrainState.BLOCKED
            self._save_state()
            return {"status": "blocked", "reason": "No verified, consent-eligible trajectories available."}

        snapshot = dataset_curator.curate_dataset(trajectories=eligible)
        if snapshot is None:
            self.record.state = AutoTrainState.BLOCKED
            self._save_state()
            return {"status": "blocked", "reason": "Dataset curation produced zero training examples."}

        dpo_pairs = self.extract_dpo_pairs(all_trajs) if self.record.policy.auto_compile_dpo_pairs else []
        dpo_path = None
        if dpo_pairs:
            dpo_path = os.path.join(self.state_dir, f"dpo_pairs_{snapshot.snapshot_id}.jsonl")
            with open(dpo_path, "w", encoding="utf-8") as f:
                for pair in dpo_pairs:
                    f.write(json.dumps(pair, ensure_ascii=False) + "\n")

        self.record.last_snapshot_id = snapshot.snapshot_id
        self.record.last_dpo_path = dpo_path
        self.record.last_dpo_count = len(dpo_pairs)

        result: Dict[str, Any] = {
            "status": "dry_run_ready" if dry_run else "submitted",
            "snapshot_id": snapshot.snapshot_id,
            "train_count": snapshot.train_count,
            "validation_count": snapshot.validation_count,
            "test_count": snapshot.test_count,
            "train_hash": snapshot.train_hash,
            "dpo_pairs_count": len(dpo_pairs),
            "dpo_path": dpo_path,
        }

        if dry_run:
            self.record.state = AutoTrainState.STAGED
            self._save_state()
            return result

        try:
            from nexus_ai.forge.trainer import finetuning_trainer
            job = finetuning_trainer.submit_job(
                dataset_snapshot_id=snapshot.snapshot_id,
                base_model=self.record.policy.base_model,
            )
            self.record.state = AutoTrainState.TRAINING
            self.record.last_job_id = job.job_id
            self.record.last_trained_at = time.time()
            self.record.last_trained_fingerprint = self._compute_fingerprint([t.id for t in eligible])
            self.record.trained_trajectory_ids = sorted(set(self.record.trained_trajectory_ids) | {t.id for t in eligible})
            self.record.history.append({
                "timestamp": self.record.last_trained_at,
                "snapshot_id": snapshot.snapshot_id,
                "job_id": job.job_id,
                "eligible_count": len(eligible),
                "dpo_pairs_count": len(dpo_pairs),
            })
            self.record.history = self.record.history[-25:]
            self._save_state()
            result["job_id"] = job.job_id
            result["job_status"] = job.status.value
            return result
        except Exception as exc:
            self.record.state = AutoTrainState.BLOCKED
            self._save_state()
            return {"status": "blocked", "reason": str(exc), "snapshot_id": snapshot.snapshot_id, "dpo_pairs_count": len(dpo_pairs)}


auto_learning_controller = AutoLearningController()
