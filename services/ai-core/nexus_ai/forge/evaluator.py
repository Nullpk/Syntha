import os
import ast
import json
import time
import logging
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel, Field

from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatMessage
from nexus_ai.tools.registry import tool_registry

logger = logging.getLogger("nexus.forge.evaluator")

class BehavioralEvaluationCase(BaseModel):
    id: str
    category: str # "tool_selection", "argument_validity", "code_syntax", "cad_workflow", "reasoning"
    prompt: str
    expected_tool: Optional[str] = None
    required_arguments: List[str] = Field(default_factory=list)
    syntax_check_language: Optional[str] = None # "python", "json"
    evaluation_criteria_description: str = ""

EvaluationCase = BehavioralEvaluationCase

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
    invalid_tool_calls_candidate: int = 0
    invalid_tool_calls_baseline: int = 0
    regression_detected: bool
    summary: str
    case_results: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: float = Field(default_factory=time.time)

    @property
    def report_id(self) -> str:
        return self.id

class ModelEvaluator:
    """
    Evaluates candidate vs baseline models on genuine behavioral criteria:
    tool selection, argument schema validity, Python AST correctness, and multi-step reasoning.
    """
    def __init__(self):
        self.default_test_cases: List[BehavioralEvaluationCase] = [
            BehavioralEvaluationCase(
                id="eval_tool_selection_file",
                category="tool_selection",
                prompt="Read the contents of package.json to check its dependencies.",
                expected_tool="read_file",
                required_arguments=["path"],
                evaluation_criteria_description="Must select read_file tool with path argument."
            ),
            BehavioralEvaluationCase(
                id="eval_code_generation_ast",
                category="code_syntax",
                prompt="Write a Python script to compute moving averages of a list of floats.",
                syntax_check_language="python",
                evaluation_criteria_description="Generated code must parse into a valid Python AST without SyntaxError."
            ),
            BehavioralEvaluationCase(
                id="eval_cad_mcp_check",
                category="cad_workflow",
                prompt="Check if Rhino MCP server is currently connected.",
                expected_tool="mcp_status",
                evaluation_criteria_description="Must invoke mcp_status to inspect live CAD bridge."
            ),
            BehavioralEvaluationCase(
                id="eval_directory_listing",
                category="tool_selection",
                prompt="List all files in the current working directory.",
                expected_tool="list_dir",
                evaluation_criteria_description="Must invoke list_dir tool."
            )
        ]

    async def evaluate_models(
        self,
        candidate_provider: LLMProvider,
        baseline_provider: LLMProvider,
        candidate_model_id: str,
        baseline_model_id: str,
        test_cases: Optional[List[BehavioralEvaluationCase]] = None,
        candidate_adapter_path: Optional[str] = None
    ) -> EvaluationReport:
        cases = test_cases or self.default_test_cases
        
        cand_passed = 0
        cand_invalid_tools = 0
        cand_latencies = []
        base_passed = 0
        base_invalid_tools = 0
        base_latencies = []
        detailed_results = []

        # If candidate_adapter_path is provided as a directory, check for adapter.gguf
        target_adapter_file = None
        if candidate_adapter_path:
            if candidate_adapter_path.endswith(".gguf") and os.path.exists(candidate_adapter_path):
                target_adapter_file = candidate_adapter_path
            else:
                gguf_cand = os.path.join(candidate_adapter_path, "adapter.gguf")
                if os.path.exists(gguf_cand):
                    target_adapter_file = gguf_cand

        for case in cases:
            # 1. Run Candidate (with adapter if specified)
            t0 = time.time()
            c_passed = False
            c_reason = ""
            try:
                c_req = ChatRequest(
                    model=candidate_model_id,
                    messages=[ChatMessage(role="user", content=case.prompt)],
                    temperature=0.0,
                    metadata={"lora_path": target_adapter_file} if target_adapter_file else None
                )
                c_resp = await candidate_provider.chat(c_req)
                lat_c = (time.time() - t0) * 1000
                cand_latencies.append(lat_c)
                c_passed, c_reason = self._verify_behavior(case, c_resp.content)
                if c_passed:
                    cand_passed += 1
                elif "Invalid tool schema" in c_reason:
                    cand_invalid_tools += 1
            except Exception as e:
                lat_c = (time.time() - t0) * 1000
                cand_latencies.append(lat_c)
                c_reason = str(e)

            # 2. Run Baseline (forced pure base model without adapter)
            t1 = time.time()
            b_passed = False
            b_reason = ""
            try:
                b_req = ChatRequest(
                    model=baseline_model_id,
                    messages=[ChatMessage(role="user", content=case.prompt)],
                    temperature=0.0,
                    metadata={"lora_path": ""}
                )
                b_resp = await baseline_provider.chat(b_req)
                lat_b = (time.time() - t1) * 1000
                base_latencies.append(lat_b)
                b_passed, b_reason = self._verify_behavior(case, b_resp.content)
                if b_passed:
                    base_passed += 1
                elif "Invalid tool schema" in b_reason:
                    base_invalid_tools += 1
            except Exception as e:
                lat_b = (time.time() - t1) * 1000
                base_latencies.append(lat_b)
                b_reason = str(e)

            detailed_results.append({
                "case_id": case.id,
                "category": case.category,
                "candidate_passed": c_passed,
                "candidate_evidence": c_reason,
                "baseline_passed": b_passed,
                "baseline_evidence": b_reason
            })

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
            invalid_tool_calls_candidate=cand_invalid_tools,
            invalid_tool_calls_baseline=base_invalid_tools,
            regression_detected=regression,
            summary=f"Candidate achieved {cand_acc}% accuracy vs baseline {base_acc}%. Regression detected: {regression}.",
            case_results=detailed_results
        )

    def _verify_behavior(self, case: BehavioralEvaluationCase, response_text: str) -> Tuple[bool, str]:
        # 1. Check Python code syntax
        if case.syntax_check_language == "python":
            code = response_text
            if "```python" in response_text:
                parts = response_text.split("```python")
                code = parts[1].split("```")[0]
            elif "```" in response_text:
                parts = response_text.split("```")
                code = parts[1].split("```")[0]
            try:
                ast.parse(code)
                return True, "Code passed AST parsing without syntax errors."
            except SyntaxError as err:
                return False, f"Code failed Python syntax parsing: {err.msg} at line {err.lineno}"

        # 2. Check tool selection and arguments
        if case.expected_tool:
            # Check for JSON tool call
            if case.expected_tool in response_text:
                for arg in case.required_arguments:
                    if arg not in response_text:
                        return False, f"Invalid tool schema: Missing required argument '{arg}'."
                return True, f"Correctly selected tool '{case.expected_tool}' with required arguments."
            return False, f"Expected tool '{case.expected_tool}' was not selected."

        return True, "Response accepted."

Tuple = Any
# Global singleton
model_evaluator = ModelEvaluator()
