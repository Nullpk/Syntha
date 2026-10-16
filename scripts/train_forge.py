import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
import json
import asyncio
from pathlib import Path

# Add services/ai-core to sys.path
root_dir = Path(__file__).resolve().parent.parent
ai_core_dir = root_dir / "services" / "ai-core"
sys.path.insert(0, str(ai_core_dir))

async def main():
    print("=" * 60)
    print("🔨 NEXUS AI - THE FORGE (CONTINUOUS DISTILLATION & TRAINING)")
    print("=" * 60)

    dataset_path = ai_core_dir / "training_data" / "distillation_pairs.jsonl"
    if not dataset_path.exists():
        print(f"❌ Dataset file not found at: {dataset_path}")
        return

    # Count trajectories
    with open(dataset_path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]

    print(f"📦 Total Verified Knowledge Trajectories: {len(lines)}")
    print("\nRecent Knowledge & Skills Ingested:")
    for line in lines[-5:]:
        try:
            entry = json.loads(line)
            prompt = entry.get("prompt") or entry.get("instruction") or "Skill"
            reason = entry.get("failed_local_reason") or "Verified Run"
            print(f"  • [{reason}] {prompt}")
        except Exception:
            pass

    print("\nStarting Background Fine-Tuning Job...")
    try:
        from nexus_ai.forge.distillation import forge
        from nexus_ai.forge.training_worker import RealTrainingWorker
        from nexus_ai.forge.training_config import TrainingConfig

        test_worker = RealTrainingWorker(TrainingConfig(base_model="nullpk-1.5b", dataset_path=str(dataset_path)))
        has_prereqs, msg = test_worker.check_prerequisites()
        print(f"\nHardware & ML Environment Check:\n  {msg}")

        job = await forge.run_background_finetune(base_model="nullpk-1.5b")
        if job:
            print(f"\n✅ Fine-Tuning Job Submitted Successfully!")
            print(f"  • Job ID: {job.id}")
            print(f"  • Status: {job.status.value}")
            print(f"  • Epochs: {job.total_epochs}")
            print(f"  • Dataset: {dataset_path.name} ({len(lines)} examples)")
            print("\nYou can also inspect live training metrics in the desktop app (Models / Forge view) or via:")
            print("  GET http://127.0.0.1:8000/forge/train/jobs")
        else:
            print("\n⚠️ No training job was created (ensure dataset is non-empty).")

    except Exception as e:
        print(f"\n❌ Training initiation notice: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
