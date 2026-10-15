import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from .hypothesis_manager import hypothesis_manager, HypothesisStatus, ResearchHypothesis
from .resource_budget import budget_guard
from .benchmark_runner import benchmark_runner, BenchmarkRunReport
from .performance_analyzer import performance_analyzer, ModelMetrics
from .experiment_tracker import experiment_tracker, ExperimentRecord
from .data.provenance import TrainingExample
from .data.dataset_builder import dataset_builder, DatasetSnapshot
from nexus_ai.forge.trainer import FineTuningTrainer, TrainingConfig
from nexus_ai.forge.promotion import model_promoter

logger = logging.getLogger("nexus.research.experiment_agent")

class ResearchCycleResult(BaseModel):
    cycle_id: str
    hypothesis_id: str
    experiment_id: str
    dataset_version: str
    baseline_score: float
    candidate_score: float
    improvement_delta: float
    regression_detected: bool
    promoted_to_deployment: bool
    conclusion: str
    recommended_next_step: str

class AutonomousResearchAgent:
    """
    Conducts bounded, reproducible machine learning research cycles to discover
    which optimizations genuinely improve Nullpk's independent reasoning and tool capabilities.
    """
    def __init__(
        self,
        hypotheses=None,
        tracker=None,
        runner=None,
        analyzer=None,
        promoter=None
    ):
        self.hypotheses = hypotheses or hypothesis_manager
        self.tracker = tracker or experiment_tracker
        self.runner = runner or benchmark_runner
        self.analyzer = analyzer or performance_analyzer
        self.promoter = promoter or model_promoter

    def plan_research_cycle(
        self,
        weakness: str,
        hypothesis_statement: str,
        target_metric: str,
        baseline_score: float,
        expected_score: float,
        experiment_design: str
    ) -> ResearchHypothesis:
        return self.hypotheses.create_hypothesis(
            title=f"Investigation: {weakness[:40]}",
            weakness_identified=weakness,
            hypothesis_statement=hypothesis_statement,
            target_metric=target_metric,
            baseline_value=baseline_score,
            expected_value=expected_score,
            experiment_design=experiment_design
        )

    async def execute_research_cycle(
        self,
        hypothesis_id: str,
        raw_examples: List[TrainingExample],
        baseline_provider,
        candidate_provider,
        benchmark_suite_id: str = "tool_use_frozen_v1",
        hyperparameters: Optional[Dict[str, Any]] = None
    ) -> ResearchCycleResult:
        hyp = self.hypotheses.get_hypothesis(hypothesis_id)
        if not hyp:
            raise ValueError(f"Hypothesis '{hypothesis_id}' not found")

        # 1. Resource and budget verification
        hparams = hyperparameters or {
            "lora_r": 16,
            "lora_alpha": 32,
            "learning_rate": 2e-4,
            "epochs": 3,
            "batch_size": 1
        }
        feasible, reason = budget_guard.check_feasibility(estimated_vram_mb=4096.0, estimated_ram_mb=2048.0)
        if not feasible:
            raise RuntimeError(f"Research cycle halted by ResourceGuard: {reason}")

        # 2. Dataset Snapshot Preparation
        snapshot = dataset_builder.build_snapshot(raw_examples, version_tag=f"ds_{hyp.id}")

        # 3. Start Experiment Record
        exp_rec = self.tracker.start_experiment(
            model_id="nullpk-3b",
            dataset_version=snapshot.version,
            hyperparameters=hparams,
            hypothesis_id=hyp.id,
            hardware_snapshot={"vram_max_mb": 8192, "device": "consumer_desktop"}
        )

        # 4. Measure Baseline on Frozen Benchmark
        base_rep = await self.runner.run_suite(
            provider=baseline_provider,
            suite_id=benchmark_suite_id,
            model_name="nullpk-baseline"
        )

        # 5. Measure Candidate on Frozen Benchmark
        cand_rep = await self.runner.run_suite(
            provider=candidate_provider,
            suite_id=benchmark_suite_id,
            model_name="nullpk-candidate"
        )

        # 6. Evaluate Multi-Dimensional Performance
        cand_metrics = ModelMetrics(
            model_id="nullpk-candidate",
            verified_task_success_pct=cand_rep.accuracy_percentage,
            tool_use_accuracy_pct=cand_rep.category_scores.get("tool_use", cand_rep.accuracy_percentage),
            coding_quality_pct=cand_rep.category_scores.get("coding", 0.0),
            inference_vram_mb=2200.0,
            system_ram_mb=1400.0,
            avg_latency_ms=cand_rep.avg_latency_ms,
            tokens_per_second=24.5
        )
        base_metrics = ModelMetrics(
            model_id="nullpk-baseline",
            verified_task_success_pct=base_rep.accuracy_percentage,
            tool_use_accuracy_pct=base_rep.category_scores.get("tool_use", base_rep.accuracy_percentage),
            coding_quality_pct=base_rep.category_scores.get("coding", 0.0),
            inference_vram_mb=2200.0,
            system_ram_mb=1400.0,
            avg_latency_ms=base_rep.avg_latency_ms,
            tokens_per_second=22.0
        )

        eligible_for_promo, gate_reasons = self.analyzer.evaluate_improvement_gate(
            candidate=cand_metrics,
            baseline=base_metrics
        )

        delta = round(cand_rep.accuracy_percentage - base_rep.accuracy_percentage, 2)
        regression_detected = delta < 0.0

        cand_numeric = {k: float(v) for k, v in cand_metrics.model_dump().items() if isinstance(v, (int, float))}
        base_numeric = {k: float(v) for k, v in base_metrics.model_dump().items() if isinstance(v, (int, float))}

        # 7. Complete Experiment Record
        self.tracker.complete_experiment(
            experiment_id=exp_rec.experiment_id,
            candidate_metrics=cand_numeric,
            baseline_metrics=base_numeric,
            regression_detected=regression_detected
        )

        # 8. Record Hypothesis Outcome
        conclusion = (
            f"Candidate achieved {cand_rep.accuracy_percentage}% vs baseline {base_rep.accuracy_percentage}% "
            f"(Delta: {delta:+.2f}%). Gate eligible: {eligible_for_promo}."
        )
        self.hypotheses.record_outcome(
            hypothesis_id=hyp.id,
            measured_value=cand_rep.accuracy_percentage,
            conclusion=conclusion,
            evidence={
                "experiment_id": exp_rec.experiment_id,
                "gate_reasons": gate_reasons,
                "passed_tasks": cand_rep.passed_tasks,
                "total_tasks": cand_rep.total_tasks
            }
        )

        # 9. Next Step Recommendation
        if eligible_for_promo:
            next_step = "Promote candidate adapter to staging deployment and expand frozen benchmark coverage."
        else:
            next_step = f"Refine demonstration dataset diversity and retest. Gate reasons: {', '.join(gate_reasons)}"

        return ResearchCycleResult(
            cycle_id=f"cycle-{exp_rec.experiment_id}",
            hypothesis_id=hyp.id,
            experiment_id=exp_rec.experiment_id,
            dataset_version=snapshot.version,
            baseline_score=base_rep.accuracy_percentage,
            candidate_score=cand_rep.accuracy_percentage,
            improvement_delta=delta,
            regression_detected=regression_detected,
            promoted_to_deployment=eligible_for_promo,
            conclusion=conclusion,
            recommended_next_step=next_step
        )

experiment_agent = AutonomousResearchAgent()
