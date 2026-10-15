import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.research.performance_analyzer")

class ModelMetrics(BaseModel):
    model_id: str
    verified_task_success_pct: float
    tool_use_accuracy_pct: float
    coding_quality_pct: float
    inference_vram_mb: float
    system_ram_mb: float
    avg_latency_ms: float
    tokens_per_second: float
    cost_per_1k_tasks: float = 0.0
    teacher_dependency_pct: float = 0.0

class ParetoFrontierResult(BaseModel):
    optimal_models: List[str]
    dominated_models: List[str]
    frontier_details: List[Dict[str, Any]]
    recommendations: List[str]

class PerformanceAnalyzer:
    """
    Computes multi-dimensional Pareto-optimal frontiers comparing candidate models
    against baseline systems across accuracy, memory, latency, and cost.
    """
    def __init__(self):
        pass

    def compute_pareto_frontier(
        self,
        candidates: List[ModelMetrics]
    ) -> ParetoFrontierResult:
        if not candidates:
            return ParetoFrontierResult(
                optimal_models=[],
                dominated_models=[],
                frontier_details=[],
                recommendations=["No models provided for Pareto analysis."]
            )

        optimal: List[ModelMetrics] = []
        dominated: List[ModelMetrics] = []

        # Objective definition:
        # Higher is better: verified_task_success_pct, tool_use_accuracy_pct, tokens_per_second
        # Lower is better: inference_vram_mb, avg_latency_ms, cost_per_1k_tasks

        for i, cand in enumerate(candidates):
            is_dominated = False
            for j, other in enumerate(candidates):
                if i == j:
                    continue
                # cand is dominated by other if other is >= in all benefits and <= in all costs, and strictly better in at least one
                better_or_equal = (
                    other.verified_task_success_pct >= cand.verified_task_success_pct and
                    other.tool_use_accuracy_pct >= cand.tool_use_accuracy_pct and
                    other.tokens_per_second >= cand.tokens_per_second and
                    other.inference_vram_mb <= cand.inference_vram_mb and
                    other.avg_latency_ms <= cand.avg_latency_ms
                )
                strictly_better = (
                    other.verified_task_success_pct > cand.verified_task_success_pct or
                    other.tool_use_accuracy_pct > cand.tool_use_accuracy_pct or
                    other.tokens_per_second > cand.tokens_per_second or
                    other.inference_vram_mb < cand.inference_vram_mb or
                    other.avg_latency_ms < cand.avg_latency_ms
                )
                if better_or_equal and strictly_better:
                    is_dominated = True
                    break

            if is_dominated:
                dominated.append(cand)
            else:
                optimal.append(cand)

        recs = []
        for opt in optimal:
            recs.append(
                f"Candidate '{opt.model_id}' is on Pareto frontier with "
                f"{opt.verified_task_success_pct}% task success at {opt.inference_vram_mb} MB VRAM "
                f"and {opt.avg_latency_ms} ms latency."
            )

        return ParetoFrontierResult(
            optimal_models=[m.model_id for m in optimal],
            dominated_models=[m.model_id for m in dominated],
            frontier_details=[m.model_dump() for m in optimal],
            recommendations=recs
        )

    def evaluate_improvement_gate(
        self,
        candidate: ModelMetrics,
        baseline: ModelMetrics,
        max_allowed_regression_pct: float = 0.0,
        max_vram_mb: float = 8192.0
    ) -> tuple[bool, List[str]]:
        """
        Determines whether candidate model qualifies for promotion over baseline.
        """
        reasons = []
        eligible = True

        if candidate.inference_vram_mb > max_vram_mb:
            eligible = False
            reasons.append(f"VRAM footprint ({candidate.inference_vram_mb} MB) exceeds maximum allowed ({max_vram_mb} MB)")

        if candidate.verified_task_success_pct < (baseline.verified_task_success_pct - max_allowed_regression_pct):
            eligible = False
            reasons.append(
                f"Task success regressed from {baseline.verified_task_success_pct}% to {candidate.verified_task_success_pct}%"
            )

        if candidate.tool_use_accuracy_pct < (baseline.tool_use_accuracy_pct - max_allowed_regression_pct):
            eligible = False
            reasons.append(
                f"Tool accuracy regressed from {baseline.tool_use_accuracy_pct}% to {candidate.tool_use_accuracy_pct}%"
            )

        # Candidate must improve at least one key metric (higher accuracy, lower VRAM, lower latency)
        improved = (
            candidate.verified_task_success_pct > baseline.verified_task_success_pct or
            candidate.tool_use_accuracy_pct > baseline.tool_use_accuracy_pct or
            candidate.inference_vram_mb < baseline.inference_vram_mb or
            candidate.avg_latency_ms < baseline.avg_latency_ms
        )

        if not improved:
            eligible = False
            reasons.append("Candidate did not demonstrate measurable improvement across any dimension")

        return eligible, reasons

performance_analyzer = PerformanceAnalyzer()
