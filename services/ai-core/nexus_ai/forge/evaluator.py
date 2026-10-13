import time
import json
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatMessage

logger = logging.getLogger("nexus.forge.evaluator")

class EvaluationCase(BaseModel):
    id: str
    prompt: str
    expected_tool: Optional[str] = None
    expected_substring: Optional[str] = None

class EvaluationReport(BaseModel):
    id: str
    candidate_model: str
    baseline_model: str
    total_test_cases: int
    candidate_passed: int
    candidate_accuracy_pct: float
    baseline_passed: int
    baseline_accuracy_pct: float
    candidate_avg_latency_ms: float
    baseline_avg_latency_ms: float
    regression_detected: bool
    summary: str
    created_at: float = Field(default_factory=time.time)

class ModelEvaluator:
    def __init__(self):
        # Standard benchmark suite for Nullpk local execution
        self.default_test_cases: List[EvaluationCase] = [
            EvaluationCase(
                id="eval_tool_calling",
                prompt="Read the contents of config.json and check if it exists",
                expected_tool="read_file"
            ),
            EvaluationCase(
                id="eval_python_coding",
                prompt="Write a python function to compute fibonacci numbers",
                expected_substring="def fibonacci"
            ),
            EvaluationCase(
                id="eval_command_exec",
                prompt="List files in the current directory",
                expected_tool="list_directory"
            )
        ]

    async def evaluate_models(
        self,
        candidate_provider: LLMProvider,
        baseline_provider: LLMProvider,
        candidate_model_id: str,
        baseline_model_id: str,
        test_cases: Optional[List[EvaluationCase]] = None
    ) -> EvaluationReport:
        cases = test_cases or self.default_test_cases
        
        cand_passed = 0
        cand_latencies = []
        base_passed = 0
        base_latencies = []

        for case in cases:
            # 1. Run Candidate
            t0 = time.time()
            try:
                c_resp = await candidate_provider.chat(ChatRequest(
                    model=candidate_model_id,
                    messages=[ChatMessage(role="user", content=case.prompt)],
                    temperature=0.1
                ))
                cand_latencies.append((time.time() - t0) * 1000)
                if self._verify_case_response(case, c_resp.content):
                    cand_passed += 1
            except Exception as e:
                cand_latencies.append((time.time() - t0) * 1000)

            # 2. Run Baseline
            t1 = time.time()
            try:
                b_resp = await baseline_provider.chat(ChatRequest(
                    model=baseline_model_id,
                    messages=[ChatMessage(role="user", content=case.prompt)],
                    temperature=0.1
                ))
                base_latencies.append((time.time() - t1) * 1000)
                if self._verify_case_response(case, b_resp.content):
                    base_passed += 1
            except Exception as e:
                base_latencies.append((time.time() - t1) * 1000)

        total = len(cases)
        cand_acc = round((cand_passed / total * 100.0), 1) if total > 0 else 0.0
        base_acc = round((base_passed / total * 100.0), 1) if total > 0 else 0.0
        cand_avg_lat = round(sum(cand_latencies) / len(cand_latencies), 1) if cand_latencies else 0.0
        base_avg_lat = round(sum(base_latencies) / len(base_latencies), 1) if base_latencies else 0.0

        regression = cand_acc < base_acc

        return EvaluationReport(
            id=f"eval_{int(time.time())}",
            candidate_model=candidate_model_id,
            baseline_model=baseline_model_id,
            total_test_cases=total,
            candidate_passed=cand_passed,
            candidate_accuracy_pct=cand_acc,
            baseline_passed=base_passed,
            baseline_accuracy_pct=base_acc,
            candidate_avg_latency_ms=cand_avg_lat,
            baseline_avg_latency_ms=base_avg_lat,
            regression_detected=regression,
            summary=f"Candidate achieved {cand_acc}% vs baseline {base_acc}%. Regression: {regression}."
        )

    def _verify_case_response(self, case: EvaluationCase, response_text: str) -> bool:
        if case.expected_tool and case.expected_tool in response_text:
            return True
        if case.expected_substring and case.expected_substring in response_text:
            return True
        return False

# Global singleton
model_evaluator = ModelEvaluator()
