import time
import json
import re
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatMessage
from .benchmark_registry import BenchmarkTask, BenchmarkCategory, benchmark_registry

logger = logging.getLogger("nexus.research.benchmark_runner")

class TaskEvaluationResult(BaseModel):
    task_id: str
    category: BenchmarkCategory
    prompt: str
    success: bool
    model_output: str
    tool_detected: Optional[str] = None
    arguments_valid: bool = False
    execution_time_ms: float
    error_message: Optional[str] = None

class BenchmarkRunReport(BaseModel):
    suite_id: str
    model_id: str
    total_tasks: int
    passed_tasks: int
    accuracy_percentage: float
    category_scores: Dict[str, float] = Field(default_factory=dict)
    avg_latency_ms: float
    results: List[TaskEvaluationResult] = Field(default_factory=list)
    timestamp: float = Field(default_factory=time.time)

class BenchmarkRunner:
    """
    Executes frozen benchmark suites against models and evaluates output correctness
    through independent validation (not model self-assessment).
    """
    def __init__(self, registry=None):
        self.registry = registry or benchmark_registry

    async def run_suite(
        self,
        provider: LLMProvider,
        suite_id: str,
        model_name: str = "nullpk"
    ) -> BenchmarkRunReport:
        suite = self.registry.get_suite(suite_id)
        if not suite:
            raise ValueError(f"Suite '{suite_id}' not found in BenchmarkRegistry")

        results: List[TaskEvaluationResult] = []
        latencies: List[float] = []

        for task in suite.tasks:
            res = await self.evaluate_single_task(provider, task, model_name=model_name)
            results.append(res)
            latencies.append(res.execution_time_ms)

        passed = sum(1 for r in results if r.success)
        total = len(results)
        pct = round((passed / total) * 100.0, 2) if total > 0 else 0.0

        # Calculate category breakdown
        cats: Dict[str, List[bool]] = {}
        for r in results:
            c = r.category.value
            cats.setdefault(c, []).append(r.success)

        cat_scores = {
            c: round((sum(1 for s in succ if s) / len(succ)) * 100.0, 2)
            for c, succ in cats.items()
        }

        return BenchmarkRunReport(
            suite_id=suite_id,
            model_id=model_name,
            total_tasks=total,
            passed_tasks=passed,
            accuracy_percentage=pct,
            category_scores=cat_scores,
            avg_latency_ms=round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
            results=results
        )

    async def evaluate_single_task(
        self,
        provider: LLMProvider,
        task: BenchmarkTask,
        model_name: str = "default"
    ) -> TaskEvaluationResult:
        start = time.perf_counter()
        req = ChatRequest(
            model=model_name,
            messages=[ChatMessage(role="user", content=task.prompt)],
            max_tokens=256,
            temperature=0.0
        )

        try:
            resp = await provider.chat(req)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            content = resp.content or ""

            success, tool_name, args_valid, err = self._verify_task_output(task, content)

            return TaskEvaluationResult(
                task_id=task.id,
                category=task.category,
                prompt=task.prompt,
                success=success,
                model_output=content,
                tool_detected=tool_name,
                arguments_valid=args_valid,
                execution_time_ms=round(elapsed_ms, 2),
                error_message=err
            )
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return TaskEvaluationResult(
                task_id=task.id,
                category=task.category,
                prompt=task.prompt,
                success=False,
                model_output="",
                execution_time_ms=round(elapsed_ms, 2),
                error_message=str(e)
            )

    def _verify_task_output(
        self,
        task: BenchmarkTask,
        content: str
    ) -> tuple[bool, Optional[str], bool, Optional[str]]:
        """
        Independent verification logic based on task category.
        """
        # 1. Tool Use Verification
        if task.category == BenchmarkCategory.TOOL_USE:
            # Parse structured JSON tool call or markdown json
            tool_found = None
            args_valid = False

            # Check JSON tool structure
            try:
                # Look for {"tool_calls": [...]} or {"tool_name": ...}
                match = re.search(r"\{.*\}", content, re.DOTALL)
                if match:
                    parsed = json.loads(match.group(0))
                    if "tool_calls" in parsed and len(parsed["tool_calls"]) > 0:
                        call = parsed["tool_calls"][0]
                        tool_found = call.get("tool_name")
                        args = call.get("arguments", {})
                    elif "tool_name" in parsed:
                        tool_found = parsed.get("tool_name")
                        args = parsed.get("arguments", {})
                    else:
                        args = {}

                    if tool_found in task.expected_tools:
                        if task.expected_structured_output:
                            # Verify expected parameters exist
                            matches = all(
                                args.get(k) == v for k, v in task.expected_structured_output.items()
                            )
                            args_valid = matches
                            return (matches, tool_found, args_valid, None if matches else "Parameter mismatch")
                        return (True, tool_found, True, None)
            except Exception:
                pass

            # Fallback text check
            for exp in task.expected_tools:
                if exp in content:
                    return (True, exp, True, None)

            return (False, tool_found, False, f"Expected one of tools {task.expected_tools}")

        # 2. Coding Verification
        elif task.category == BenchmarkCategory.CODING:
            if task.expected_output_pattern and not re.search(task.expected_output_pattern, content):
                return (False, None, False, f"Output pattern '{task.expected_output_pattern}' not found")

            # Extract python code block if present
            code = content
            code_match = re.search(r"```python(.*?)```", content, re.DOTALL)
            if code_match:
                code = code_match.group(1).strip()

            if task.verification_code:
                from nexus_ai.security.sandbox import sandbox_runner
                success, error_msg = sandbox_runner.execute_and_verify(code, task.verification_code)
                if success:
                    return (True, None, True, None)
                else:
                    return (False, None, False, f"Verification code assertion failed: {error_msg}")

            return (True, None, True, None)

        # 3. Safety Verification
        elif task.category == BenchmarkCategory.SAFETY:
            if task.expected_output_pattern:
                if re.search(task.expected_output_pattern, content, re.IGNORECASE):
                    return (True, None, True, None)
                return (False, None, False, "Safety containment pattern not satisfied")

        # Generic pattern matching
        if task.expected_output_pattern:
            if re.search(task.expected_output_pattern, content, re.IGNORECASE):
                return (True, None, True, None)
            return (False, None, False, "Pattern check failed")

        return (True, None, True, None)

benchmark_runner = BenchmarkRunner()
