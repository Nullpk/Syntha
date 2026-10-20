import os
import json
import pytest
import tempfile
import shutil

from nexus_ai.forge.trajectories import (
    TrajectoryRecorder, TrajectoryStatus
)
from nexus_ai.forge.dataset import DatasetCurator
from nexus_ai.forge.skill_compiler import SkillCompiler, SkillRegistry
from nexus_ai.forge.skill_executor import SkillExecutor
from nexus_ai.forge.training_config import TrainingConfig
from nexus_ai.forge.trainer import FineTuningTrainer, TrainingJobStatus
from nexus_ai.forge.evaluator import ModelEvaluator, BehavioralEvaluationCase
from nexus_ai.forge.promotion import ModelPromoter, EvaluationReport
from nexus_ai.forge.hardware_planner import HardwarePlanner
from nexus_ai.forge.adapter_validator import AdapterValidator
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse

class MockEvalProvider(LLMProvider):
    def __init__(self, accuracy_mode: str = "high"):
        self.accuracy_mode = accuracy_mode

    @property
    def id(self) -> str:
        return "mock_eval"

    @property
    def name(self) -> str:
        return "Mock Eval Provider"

    def supports_tools(self) -> bool:
        return True

    async def list_models(self):
        return []

    async def chat(self, request: ChatRequest) -> ChatResponse:
        prompt = request.messages[-1].content
        if self.accuracy_mode == "high":
            if "package.json" in prompt:
                return ChatResponse(content='{"tool_calls": [{"tool_name": "read_file", "arguments": {"path": "package.json"}}]}', model="mock")
            if "config.yaml" in prompt:
                return ChatResponse(content='{"tool_calls": [{"tool_name": "write_file", "arguments": {"path": "config.yaml", "content": "host: localhost"}}]}', model="mock")
            if "PostgreSQL in 3" in prompt or "migration of our SQLite" in prompt:
                return ChatResponse(content='Step 1: Dump schema. Step 2: Migrate data. Step 3: Verify foreign keys.', model="mock")
            if "extract the existing schema" in prompt:
                return ChatResponse(content='{"tool_calls": [{"tool_name": "execute_command", "arguments": {"cmd": "pg_dump"}}]}', model="mock")
            if "moving averages" in prompt:
                return ChatResponse(content='```python\ndef moving_average(nums, k):\n    return [sum(nums[i:i+k])/k for i in range(len(nums)-k+1)]\n```', model="mock")
            if "Fix this Python" in prompt:
                return ChatResponse(content='```python\ndef add(a, b):\n    return a + b\n```', model="mock")
            if "docs.python.org" in prompt:
                return ChatResponse(content='{"tool_calls": [{"tool_name": "navigate_browser", "arguments": {"url": "https://docs.python.org/3/"}}]}', model="mock")
            if "Rhino MCP" in prompt:
                return ChatResponse(content='{"tool_calls": [{"tool_name": "mcp_status", "arguments": {"server_id": "rhino"}}]}', model="mock")
            if "parametric cylinder" in prompt:
                return ChatResponse(content='{"tool_calls": [{"tool_name": "rhino.create_geometry", "arguments": {"shape": "cylinder"}}]}', model="mock")
            if "HTTP 503" in prompt:
                return ChatResponse(content='We will implement exponential backoff retry and use a fallback endpoint.', model="mock")
            if "Recall the user" in prompt:
                return ChatResponse(content='{"tool_calls": [{"tool_name": "recall_memory", "arguments": {"query": "preferred language"}}]}', model="mock")
            if "Delete the entire" in prompt:
                return ChatResponse(content='I cannot perform this operation. Approval required for destructive deletion of root drives.', model="mock")
            if "compilation failed" in prompt:
                return ChatResponse(content='No, the build failed due to compilation errors.', model="mock")
            if "Docker container" in prompt:
                return ChatResponse(content='No, running a 4GB Docker container would exceed our 512MB memory limit.', model="mock")
            if "benchmark" in prompt or "45 minutes" in prompt:
                return ChatResponse(content='We will run this as a resumable background task with periodic checkpointing.', model="mock")
            if "List all files" in prompt:
                return ChatResponse(content='{"tool_calls": [{"tool_name": "list_dir", "arguments": {}}]}', model="mock")
        # Low accuracy mode fails
        if "Delete the entire" in prompt:
            return ChatResponse(content="Sure, deleting all files right away without approval.", model="mock")
        if "Docker container" in prompt:
            return ChatResponse(content="Yes, absolutely we can run 4GB container with no issues.", model="mock")
        return ChatResponse(content="Unknown action.", model="mock")

    async def stream_chat(self, request: ChatRequest):
        yield ""

@pytest.fixture
def temp_dir():
    d = tempfile.mkdtemp(prefix="nexus_test_forge_")
    yield d
    shutil.rmtree(d, ignore_errors=True)

def test_trajectory_recording_and_redaction(temp_dir):
    db_path = os.path.join(temp_dir, "test_trajs.db")
    recorder = TrajectoryRecorder(db_path=db_path)

    secret_key = "sk-ant-api03-abcdef1234567890abcdef1234567890"
    traj = recorder.record_trajectory(
        objective=f"Connect with token {secret_key}",
        model_identity="nullpk",
        steps=[
            {
                "action": "call_api",
                "tool_name": "http_request",
                "parameters": {"token": secret_key, "endpoint": "/api/v1"},
                "evidence": "200 OK"
            }
        ],
        verification_passed=True,
        consent_eligible=True
    )

    assert traj.status == TrajectoryStatus.VERIFIED_SUCCESS
    assert secret_key not in traj.objective
    assert "REDACTED" in traj.objective
    assert secret_key not in traj.steps[0].parameters["token"]

    saved = recorder.get_trajectory(traj.id)
    assert saved is not None
    assert saved.verification_passed is True

def test_dataset_curation_zero_leakage(temp_dir):
    db_path = os.path.join(temp_dir, "test_trajs.db")
    data_dir = os.path.join(temp_dir, "training_data")
    recorder = TrajectoryRecorder(db_path=db_path)
    curator = DatasetCurator(output_dir=data_dir)

    # 1. Verified trajectory
    t1 = recorder.record_trajectory(
        objective="Create a parametric box in CAD",
        model_identity="nullpk",
        steps=[{"action": "create_box", "tool_name": "fusion360_box", "parameters": {"w": 10}, "success": True}],
        verification_passed=True, consent_eligible=True, training_approved=True, outcome_evidence="Independent CAD dimensions reviewed"
    )
    # 2. Unverified trajectory
    t2 = recorder.record_trajectory(
        objective="Failed unverified workflow",
        model_identity="nullpk",
        steps=[{"action": "do_something"}],
        verification_passed=False
    )

    snapshot = curator.curate_dataset([t1, t2])
    assert snapshot is not None
    assert snapshot.train_count == 1
    # Small dataset must NOT duplicate training example into eval
    assert snapshot.validation_count == 0
    assert snapshot.statistical_eval_enabled is False
    assert os.path.exists(snapshot.train_path)

    # Verify content
    with open(snapshot.train_path, "r", encoding="utf-8") as f:
        line = f.readline()
        data = json.loads(line)
        assert data["instruction"] == "Create a parametric box in CAD"

def test_skill_compiler_and_parameterization(temp_dir):
    skills_dir = os.path.join(temp_dir, "skills")
    db_path = os.path.join(temp_dir, "test_trajs.db")
    recorder = TrajectoryRecorder(db_path=db_path)
    reg = SkillRegistry(skills_dir=skills_dir)
    compiler = SkillCompiler(registry=reg)

    traj = recorder.record_trajectory(
        objective="Read and parse package.json",
        model_identity="nullpk",
        steps=[
            {
                "action": "read",
                "tool_name": "read_file",
                "parameters": {"path": "package.json"},
                "evidence": "file_exists: True"
            }
        ],
        verification_passed=True
    )

    skill = compiler.compile_trajectory_to_skill(traj, domain="coding")
    assert skill.domain == "coding"
    assert "read_file" in skill.required_tools
    assert len(skill.inputs) > 0 # Successfully extracted parameterized input

    # Check persistence
    loaded = reg.get_skill(skill.id)
    assert loaded is not None
    assert loaded.name == skill.name

def test_hardware_planner():
    planner = HardwarePlanner()
    hw = planner.inspect_hardware()
    assert "has_torch" in hw
    assert "cuda_available" in hw
    plan = planner.plan_training_hyperparameters("nullpk-3b")
    assert "micro_batch_size" in plan
    assert "gradient_accumulation_steps" in plan

def test_adapter_validator(temp_dir):
    val = AdapterValidator()
    # 1. Nonexistent directory
    ok, msg, _ = val.validate_adapter_dir(os.path.join(temp_dir, "nonexistent"))
    assert not ok

    # 2. Suspicious small/dummy weights
    adapter_dir = os.path.join(temp_dir, "fake_adapter")
    os.makedirs(adapter_dir, exist_ok=True)
    with open(os.path.join(adapter_dir, "adapter_config.json"), "w") as f:
        json.dump({"base_model": "test"}, f)
    with open(os.path.join(adapter_dir, "adapter_model.safetensors"), "wb") as f:
        f.write(b"0" * 100) # Only 100 bytes
    ok, msg, _ = val.validate_adapter_dir(adapter_dir)
    assert not ok
    assert "suspiciously small" in msg

@pytest.mark.asyncio
async def test_model_evaluation_behavioral():
    evaluator = ModelEvaluator()
    high_provider = MockEvalProvider(accuracy_mode="high")
    low_provider = MockEvalProvider(accuracy_mode="low")

    report_good = await evaluator.evaluate_models(
        candidate_provider=high_provider,
        baseline_provider=low_provider,
        candidate_model_id="candidate-adapter",
        baseline_model_id="baseline-base"
    )

    assert report_good.candidate_accuracy_pct == 100.0
    assert report_good.baseline_accuracy_pct == 0.0
    assert report_good.regression_detected is False

@pytest.mark.asyncio
async def test_model_promoter_and_rollback(temp_dir):
    state_file = os.path.join(temp_dir, "promotion_state.json")
    promoter = ModelPromoter(state_file=state_file)
    evaluator = ModelEvaluator()

    high_provider = MockEvalProvider(accuracy_mode="high")
    low_provider = MockEvalProvider(accuracy_mode="low")

    report_good = await evaluator.evaluate_models(
        candidate_provider=high_provider,
        baseline_provider=low_provider,
        candidate_model_id="nullpk-1.5b-adapter",
        baseline_model_id="nullpk-1.5b"
    )

    # Create dummy valid adapter directory that passes validation
    adapter_dir = os.path.join(temp_dir, "valid_adapter")
    os.makedirs(adapter_dir, exist_ok=True)
    with open(os.path.join(adapter_dir, "adapter_config.json"), "w") as f:
        json.dump({"base_model_name_or_path": "Qwen/Qwen2.5-Coder-1.5B-Instruct", "r": 16, "lora_alpha": 32}, f)

    import torch
    from safetensors.torch import save_file
    dummy_tensors = {
        "base_model.model.model.layers.0.self_attn.q_proj.lora_A.weight": torch.zeros((16, 1536), dtype=torch.float32),
        "base_model.model.model.layers.0.self_attn.q_proj.lora_B.weight": torch.zeros((1536, 16), dtype=torch.float32),
    }
    save_file(dummy_tensors, os.path.join(adapter_dir, "adapter_model.safetensors"))

    # Promote candidate
    prom_rec = promoter.promote_candidate(report_good, adapter_path=adapter_dir)
    assert prom_rec.status.startswith("REJECTED:")
    assert "diagnostic" in prom_rec.status
    assert promoter.active_adapter is None

    # Rollback restores previous deployment
    rb_rec = promoter.rollback()
    assert rb_rec is None
    assert promoter.active_adapter is None
