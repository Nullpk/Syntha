import json
import os
from typing import Dict, List, Any
from datetime import datetime

class DistillationEngine:
    """
    The core of Nexus AI's self-improvement loop (The Forge).
    
    The local foundational model is called "Nullpk" (Null package) - representing 
    an empty box. When Nullpk fails or is unsure, the system falls back to a 
    heavy cloud model (GPT-4o / Claude 3.5 / Gemini). If the cloud model succeeds,
    this engine captures the exact trajectory (prompt + steps + tools used)
    and formats it as a high-quality synthetic training example.
    
    In the background, it runs LoRA/QLoRA fine-tuning on Nullpk 
    so it learns to solve that exact class of problems without absorbing the entire internet.
    Over time, the empty box becomes incredibly intelligent.
    """
    
    def __init__(self, data_dir: str = None):
        if data_dir is None:
            self.data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "training_data"))
        else:
            self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self.dataset_file = os.path.join(self.data_dir, "distillation_pairs.jsonl")


    def capture_trajectory(self, prompt: str, local_failure_reason: str, cloud_successful_steps: List[Dict[str, Any]]):
        """
        Records cloud teacher demonstration and independently verifies outcome.
        """
        from nexus_ai.forge.trajectories import trajectory_recorder
        from nexus_ai.agent.verifier import outcome_verifier
        
        # Independently verify the steps
        v_res = outcome_verifier.verify_trajectory_steps(cloud_successful_steps)
        is_verified = v_res.get("verified", False)

        # Save to SQLite trajectory store with truthful verification state
        traj = trajectory_recorder.record_trajectory(
            objective=prompt,
            model_identity=local_failure_reason,
            steps=cloud_successful_steps,
            provenance="cloud_teacher",
            verification_passed=is_verified,
            consent_eligible=True
        )

        # Only append to distillation dataset file if verified
        if is_verified:
            trajectory = {
                "id": traj.id,
                "timestamp": datetime.utcnow().isoformat(),
                "prompt": prompt,
                "failed_local_reason": local_failure_reason,
                "target_response": cloud_successful_steps,
                "instruction": prompt,
                "output": json.dumps(cloud_successful_steps),
                "verification_evidence": v_res.get("evidence", "")
            }
            with open(self.dataset_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(trajectory) + "\n")
            print(f"[The Forge] Captured VERIFIED trajectory {traj.id}. Added to {self.dataset_file}")
        else:
            print(f"[The Forge] Captured UNVERIFIED trajectory {traj.id}: {v_res.get('evidence')}. Excluded from training set.")
        
    async def run_background_finetune(self, base_model: str = "nullpk-1.5b"):
        """
        Runs real background fine-tuning through FineTuningTrainer.
        """
        from nexus_ai.forge.trainer import finetuning_trainer
        from nexus_ai.forge.training_config import TrainingConfig

        if not os.path.exists(self.dataset_file) or os.path.getsize(self.dataset_file) == 0:
            print("[The Forge] No data to train on.")
            return None

        config = TrainingConfig(
            base_model=base_model,
            dataset_path=self.dataset_file
        )
        job = await finetuning_trainer.submit_job(config)
        print(f"[The Forge] Submitted real training job: {job.id}")
        return job
        
    def get_stats(self) -> Dict[str, Any]:
        from nexus_ai.forge.trajectories import trajectory_recorder, TrajectoryStatus
        from nexus_ai.forge.trainer import finetuning_trainer

        trajs = trajectory_recorder.list_trajectories(limit=10)
        jobs = finetuning_trainer.list_jobs(limit=5)

        count = len(trajectory_recorder.list_trajectories())
        recent = []
        for t in trajs[:5]:
            recent.append({
                "topic": t.objective[:50] + ("..." if len(t.objective) > 50 else ""),
                "source": t.provenance,
                "time": datetime.fromtimestamp(t.created_at).strftime("%Y-%m-%d %H:%M")
            })

        latest_job = jobs[0] if jobs else None
        current_loss = latest_job.train_loss if latest_job and latest_job.train_loss is not None else None

        return {
            "total_examples": count,
            "current_loss": current_loss, # Real measured loss or None (Section 15.4: 'Not measured' when unavailable)
            "intelligence_score": None, # Prohibited simulated intelligence score eliminated
            "recent_activity": recent,
            "total_training_jobs": len(jobs),
            "latest_job_status": latest_job.status.value if latest_job else "NONE"
        }

# Singleton instance
forge = DistillationEngine()
