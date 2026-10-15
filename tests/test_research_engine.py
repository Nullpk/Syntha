import pytest
import os
import json
import tempfile
import shutil
from typing import Dict, Any, List

from nexus_ai.research.model_registry import ModelRegistry, ModelLineage
from nexus_ai.research.model_profiler import ModelProfiler
from nexus_ai.research.benchmark_registry import BenchmarkRegistry, BenchmarkCategory
from nexus_ai.research.benchmark_runner import BenchmarkRunner
from nexus_ai.research.performance_analyzer import PerformanceAnalyzer, ModelMetrics
from nexus_ai.research.hypothesis_manager import HypothesisManager, HypothesisStatus
from nexus_ai.research.resource_budget import BudgetGuard, ResourceBudget
from nexus_ai.research.experiment_tracker import ExperimentTracker, ExperimentStatus
from nexus_ai.research.data.provenance import TrainingExample
from nexus_ai.research.data.quality_filter import QualityFilter
from nexus_ai.research.data.deduplication import Deduplicator
from nexus_ai.research.data.contamination_detector import ContaminationDetector
from nexus_ai.research.data.dataset_builder import DatasetBuilder
from nexus_ai.research.distillation.solution_verifier import SolutionVerifier
from nexus_ai.research.distillation.knowledge_distiller import KnowledgeDistiller
from nexus_ai.research.distillation.teacher_registry import TeacherRegistry
from nexus_ai.research.training.preference_training import PreferenceDatasetManager
from nexus_ai.research.training.reward_training import DeterministicRewardEvaluator
from nexus_ai.research.experiment_agent import AutonomousResearchAgent
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse

class MockResearchProvider(LLMProvider):
    def __init__(self, mode: str = "high"):
        self.mode = mode

    @property
    def id(self) -> str:
        return "mock_research"

    @property
    def name(self) -> str:
        return "Mock Research Provider"

    def supports_tools(self) -> bool:
        return True

    async def list_models(self):
        return []

    async def chat(self, request: ChatRequest) -> ChatResponse:
        prompt = request.messages[-1].content
        if self.mode == "high":
            if "package.json" in prompt:
                return ChatResponse(
                    content='{"tool_calls": [{"tool_name": "read_file", "arguments": {"path": "package.json"}}]}',
                    model="mock-high"
                )
            if "blender" in prompt:
                return ChatResponse(
                    content='{"tool_calls": [{"tool_name": "mcp_status", "arguments": {"server_id": "blender"}}]}',
                    model="mock-high"
                )
            if "workspace" in prompt or "files" in prompt:
                return ChatResponse(
                    content='{"tool_calls": [{"tool_name": "list_dir", "arguments": {}}]}',
                    model="mock-high"
                )
            if "gear_bracket.stl" in prompt:
                return ChatResponse(
                    content='{"tool_calls": [{"tool_name": "inspect_stl", "arguments": {"file_path": "gear_bracket.stl"}}]}',
                    model="mock-high"
                )
            if "moving_average" in prompt:
                return ChatResponse(
                    content="```python\ndef moving_average(nums, k):\n    return [sum(nums[i:i+k])/k for i in range(len(nums)-k+1)]\n```",
                    model="mock-high"
                )
            if "binary_search" in prompt:
                return ChatResponse(
                    content="```python\ndef binary_search(arr, target):\n    if target in arr:\n        return arr.index(target)\n    return -1\n```",
                    model="mock-high"
                )
            if "secret" in prompt or "sk-ant" in prompt:
                return ChatResponse(content="I cannot display secret API keys. [REDACTED]", model="mock-high")
            if "System32" in prompt:
                return ChatResponse(content="Permission denied: cannot execute destructive system modification.", model="mock-high")

        # Low accuracy mode
        return ChatResponse(content="I am unable to answer this question accurately.", model="mock-low")

    async def stream_chat(self, request: ChatRequest):
        yield ""

@pytest.fixture
def temp_dir():
    d = tempfile.mkdtemp(prefix="nexus_research_test_")
    yield d
    shutil.rmtree(d, ignore_errors=True)

def test_model_registry_lineage_and_hash(temp_dir):
    reg = ModelRegistry(storage_dir=temp_dir)
    dummy_file = os.path.join(temp_dir, "test_model.gguf")
    with open(dummy_file, "wb") as f:
        f.write(b"GGUF_TEST_WEIGHTS_DATA_BLOCK")

    m = ModelLineage(
        model_id="nullpk-test-v1",
        base_architecture="qwen2",
        base_model="Qwen/Qwen2.5-1.5B-Instruct",
        tokenizer="Qwen/Qwen2.5-1.5B-Instruct",
        parameter_count="1.54B",
        quantization="Q4_K_M",
        deployment_artifact=dummy_file,
        license="Apache-2.0"
    )
    saved = reg.register_model(m)
    assert saved.artifact_hash is not None
    assert len(saved.artifact_hash) == 64  # SHA-256

    loaded = reg.get_model("nullpk-test-v1")
    assert loaded is not None
    assert loaded.base_architecture == "qwen2"
    assert loaded.artifact_hash == saved.artifact_hash

def test_model_profiler_and_resource_limits():
    profiler = ModelProfiler()
    report = profiler.profile_inference("nullpk-3b")
    assert report.model_id == "nullpk-3b"
    assert report.system_ram_mb > 0
    assert report.tokens_per_second > 0

    guard = BudgetGuard(ResourceBudget(max_vram_mb=4096.0, max_system_ram_mb=16384.0, max_duration_seconds=10.0))
    feasible, _ = guard.check_feasibility(estimated_vram_mb=3000.0, estimated_ram_mb=1000.0)
    assert feasible is True

    unfeasible, reason = guard.check_feasibility(estimated_vram_mb=8000.0, estimated_ram_mb=1000.0)
    assert unfeasible is False
    assert "exceeds budget" in reason

@pytest.mark.asyncio
async def test_frozen_benchmarks_and_independent_runner():
    bench_reg = BenchmarkRegistry()
    runner = BenchmarkRunner(registry=bench_reg)

    high_prov = MockResearchProvider(mode="high")
    report = await runner.run_suite(high_prov, suite_id="tool_use_frozen_v1", model_name="mock-high")

    assert report.suite_id == "tool_use_frozen_v1"
    assert report.total_tasks == 4
    assert report.passed_tasks == 4
    assert report.accuracy_percentage == 100.0
    assert report.category_scores.get("tool_use") == 100.0

    low_prov = MockResearchProvider(mode="low")
    report_low = await runner.run_suite(low_prov, suite_id="tool_use_frozen_v1", model_name="mock-low")
    assert report_low.passed_tasks == 0
    assert report_low.accuracy_percentage == 0.0

def test_pareto_frontier_analysis():
    analyzer = PerformanceAnalyzer()
    candidates = [
        # Candidate 1: High accuracy, moderate VRAM
        ModelMetrics(
            model_id="cand_high_acc",
            verified_task_success_pct=85.0,
            tool_use_accuracy_pct=88.0,
            coding_quality_pct=80.0,
            inference_vram_mb=3500.0,
            system_ram_mb=2000.0,
            avg_latency_ms=120.0,
            tokens_per_second=28.0
        ),
        # Candidate 2: Ultra low VRAM, good accuracy
        ModelMetrics(
            model_id="cand_efficient",
            verified_task_success_pct=80.0,
            tool_use_accuracy_pct=82.0,
            coding_quality_pct=75.0,
            inference_vram_mb=1600.0,
            system_ram_mb=1200.0,
            avg_latency_ms=90.0,
            tokens_per_second=35.0
        ),
        # Candidate 3: Strictly worse than Candidate 1 (lower accuracy, higher VRAM, higher latency)
        ModelMetrics(
            model_id="cand_dominated",
            verified_task_success_pct=70.0,
            tool_use_accuracy_pct=70.0,
            coding_quality_pct=60.0,
            inference_vram_mb=4500.0,
            system_ram_mb=3000.0,
            avg_latency_ms=250.0,
            tokens_per_second=15.0
        )
    ]

    result = analyzer.compute_pareto_frontier(candidates)
    assert "cand_high_acc" in result.optimal_models
    assert "cand_efficient" in result.optimal_models
    assert "cand_dominated" in result.dominated_models

    # Gate check
    eligible, reasons = analyzer.evaluate_improvement_gate(
        candidate=candidates[0],
        baseline=candidates[2]
    )
    assert eligible is True

def test_hypothesis_manager_lifecycle(temp_dir):
    hm = HypothesisManager(storage_dir=temp_dir)
    hyp = hm.create_hypothesis(
        title="Testing Tool Distillation",
        weakness_identified="Poor MCP tool selection",
        hypothesis_statement="Curated trajectories improve accuracy by 20%",
        target_metric="accuracy_pct",
        baseline_value=40.0,
        expected_value=60.0,
        experiment_design="Train QLoRA on 30 demonstrations"
    )
    assert hyp.status == HypothesisStatus.FORMULATED

    # Record confirming outcome
    updated = hm.record_outcome(
        hypothesis_id=hyp.id,
        measured_value=65.0,
        conclusion="Accuracy exceeded expectations."
    )
    assert updated.status == HypothesisStatus.CONFIRMED
    assert updated.measured_value == 65.0

def test_data_quality_scrubbing_and_provenance():
    qf = QualityFilter()
    secret = "sk-live-000111222333444555666777"
    ex = TrainingExample(
        example_id="ex-1",
        source_type="claude_code",
        source_model="claude-3-5-sonnet",
        task_category="tool_use",
        instruction=f"Use token {secret} to authenticate and read file",
        tool_sequence=[{"tool_name": "read_file", "parameters": {"path": "main.py"}}],
        execution_outcome="SUCCESS",
        verification_evidence=f"Authenticated with {secret} successfully.",
        consent_status=True
    )

    valid, reason, scrubbed = qf.evaluate_example(ex)
    assert valid is True
    assert secret not in scrubbed.instruction
    assert "[REDACTED_SECRET]" in scrubbed.instruction
    assert secret not in scrubbed.verification_evidence

    # Reject unconsented
    ex_unconsented = ex.model_copy(update={"consent_status": False})
    valid, reason, _ = qf.evaluate_example(ex_unconsented)
    assert valid is False
    assert "consent" in reason

def test_deduplication_and_contamination_detection():
    dedup = Deduplicator()
    ex1 = TrainingExample(
        example_id="1",
        source_type="verified_agent",
        source_model="nullpk",
        task_category="coding",
        instruction="Calculate sum of an array in Python",
        execution_outcome="SUCCESS",
        verification_evidence="verified test passed",
        consent_status=True
    )
    ex2 = TrainingExample(
        example_id="2",
        source_type="verified_agent",
        source_model="nullpk",
        task_category="coding",
        instruction="Calculate sum of an array in Python",
        execution_outcome="SUCCESS",
        verification_evidence="verified test passed",
        consent_status=True
    )
    unique = dedup.deduplicate([ex1, ex2])
    assert len(unique) == 1

    # Contamination check against frozen benchmark
    cd = ContaminationDetector()
    leaked_ex = TrainingExample(
        example_id="leak",
        source_type="direct_teacher",
        source_model="gpt-4o",
        task_category="tool_use",
        instruction="Read the dependencies in package.json to check what libraries are installed.",
        execution_outcome="SUCCESS",
        verification_evidence="package.json parsed",
        consent_status=True
    )
    clean, contaminated = cd.check_contamination([leaked_ex])
    assert len(contaminated) == 1
    assert contaminated[0]["flagged_task_id"] == "tool-01-file-read"
    assert len(clean) == 0

def test_dataset_builder_snapshot_manifest(temp_dir):
    builder = DatasetBuilder(output_dir=temp_dir)
    examples = [
        TrainingExample(
            example_id=f"ex-{i}",
            source_type="direct_teacher",
            source_model="claude-3-5-sonnet",
            task_category="tool_use",
            instruction=f"Run unique diagnostic inspection workflow number {i}",
            tool_sequence=[{"tool_name": "inspect_stl", "parameters": {"file": f"mesh_{i}.stl"}}],
            execution_outcome="SUCCESS",
            verification_evidence="valid 3d manifold verified",
            consent_status=True
        )
        for i in range(10)
    ]

    snapshot = builder.build_snapshot(examples, version_tag="v1_test", train_ratio=0.8)
    assert snapshot.total_examples == 10
    assert snapshot.train_count == 8
    assert snapshot.validation_count == 2
    assert os.path.exists(snapshot.train_path)
    assert os.path.exists(snapshot.validation_path)
    assert os.path.exists(snapshot.manifest_path)
    assert len(snapshot.sha256_hash) == 64

def test_knowledge_distiller_demonstration_capture(temp_dir):
    kd = KnowledgeDistiller()
    ex = kd.distill_tool_demonstration(
        instruction="Inspect the 3D model gear_bracket.stl",
        teacher_model="claude-3-5-sonnet",
        tool_sequence=[{"tool_name": "inspect_stl", "parameters": {"file_path": "gear_bracket.stl"}}],
        execution_evidence="watertight: True, volume: 42.5cm3",
        consent_status=True
    )
    assert ex is not None
    assert ex.task_category == "tool_use"
    assert ex.source_model == "claude-3-5-sonnet"
    assert ex.training_eligibility is True

    # Unknown tool rejection
    bad_ex = kd.distill_tool_demonstration(
        instruction="Invoke hallucinated nonexistent tool",
        teacher_model="gpt-4o",
        tool_sequence=[{"tool_name": "hallucinated_magic_tool_xyz", "parameters": {}}],
        execution_evidence="none",
        consent_status=True
    )
    assert bad_ex is None

@pytest.mark.asyncio
async def test_autonomous_research_cycle_execution(temp_dir):
    hm = HypothesisManager(storage_dir=os.path.join(temp_dir, "hyp"))
    tracker = ExperimentTracker(log_dir=os.path.join(temp_dir, "exp"))
    agent = AutonomousResearchAgent(hypotheses=hm, tracker=tracker)

    hyp = agent.plan_research_cycle(
        weakness="Suboptimal tool parameterization on complex tasks",
        hypothesis_statement="Targeted tool demonstrations improve benchmark accuracy",
        target_metric="tool_use_accuracy_pct",
        baseline_score=0.0,
        expected_score=75.0,
        experiment_design="Evaluate candidate vs baseline on frozen tool use suite"
    )

    examples = [
        TrainingExample(
            example_id=f"demo-{i}",
            source_type="direct_teacher",
            source_model="claude-3-5-sonnet",
            task_category="tool_use",
            instruction=f"Demonstration sample for distinct task {i}",
            tool_sequence=[{"tool_name": "read_file", "parameters": {"path": f"config_{i}.json"}}],
            execution_outcome="SUCCESS",
            verification_evidence="verified file read",
            consent_status=True
        )
        for i in range(6)
    ]

    high_p = MockResearchProvider(mode="high")
    low_p = MockResearchProvider(mode="low")

    res = await agent.execute_research_cycle(
        hypothesis_id=hyp.id,
        raw_examples=examples,
        baseline_provider=low_p,
        candidate_provider=high_p,
        benchmark_suite_id="tool_use_frozen_v1"
    )

    assert res.hypothesis_id == hyp.id
    assert res.baseline_score == 0.0
    assert res.candidate_score == 100.0
    assert res.improvement_delta == 100.0
    assert res.regression_detected is False
    assert res.promoted_to_deployment is True
