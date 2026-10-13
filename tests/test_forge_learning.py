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
from nexus_ai.forge.training_config import TrainingConfig
from nexus_ai.forge.trainer import FineTuningTrainer, TrainingJobStatus
from nexus_ai.forge.evaluator import ModelEvaluator, EvaluationCase
from nexus_ai.forge.promotion import ModelPromoter, EvaluationReport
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
            if "read_file" in prompt or "config.json" in prompt:
                return ChatResponse(content='Invoking tool read_file on config.json', model="mock")
            if "fibonacci" in prompt:
                return ChatResponse(content='def fibonacci(n): return n if n <= 1 else fibonacci(n-1) + fibonacci(n-2)', model="mock")
            if "List files" in prompt:
                return ChatResponse(content='Invoking tool list_directory', model="mock")
        # Low accuracy mode fails
        return ChatResponse(content='I cannot do this.', model="mock")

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

def test_dataset_curation(temp_dir):
    db_path = os.path.join(temp_dir, "test_trajs.db")
    data_dir = os.path.join(temp_dir, "training_data")
    recorder = TrajectoryRecorder(db_path=db_path)
    curator = DatasetCurator(output_dir=data_dir)

    # 1. Verified trajectory
    t1 = recorder.record_trajectory(
        objective="Create a parametric box in CAD",
        model_identity="nullpk",
        steps=[{"action": "create_box", "tool_name": "fusion360_box", "parameters": {"w": 10}}],
        verification_passed=True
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
    assert os.path.exists(snapshot.train_path)

    # Verify content
    with open(snapshot.train_path, "r", encoding="utf-8") as f:
        line = f.readline()
        data = json.loads(line)
        assert data["instruction"] == "Create a parametric box in CAD"

def test_skill_compiler(temp_dir):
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
    assert "file.read" in skill.permissions

    # Check persistence
    loaded = reg.get_skill(skill.id)
    assert loaded is not None
    assert loaded.name == skill.name

@pytest.mark.asyncio
async def test_model_evaluation_and_promotion(temp_dir):
    state_file = os.path.join(temp_dir, "promotion_state.json")
    promoter = ModelPromoter(state_file=state_file)
    evaluator = ModelEvaluator()

    high_provider = MockEvalProvider(accuracy_mode="high")
    low_provider = MockEvalProvider(accuracy_mode="low")

    # 1. Evaluate high candidate vs low baseline
    report_good = await evaluator.evaluate_models(
        candidate_provider=high_provider,
        baseline_provider=low_provider,
        candidate_model_id="candidate-adapter",
        baseline_model_id="baseline-base"
    )

    assert report_good.candidate_accuracy_pct == 100.0
    assert report_good.baseline_accuracy_pct == 0.0
    assert report_good.regression_detected is False

    # 2. Promote candidate
    prom_rec = promoter.promote_candidate(report_good, adapter_path="/fake/adapter")
    assert prom_rec.status == "PROMOTED"
    assert promoter.active_adapter == "/fake/adapter"

    # 3. Rollback
    rb_rec = promoter.rollback()
    assert rb_rec is not None
    assert rb_rec.status == "ROLLED_BACK"
    assert promoter.active_adapter is None
