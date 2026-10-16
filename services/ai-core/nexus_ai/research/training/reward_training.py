import ast
import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel

logger = logging.getLogger("nexus.research.training.reward")

class RewardSignal(BaseModel):
    task_id: str
    reward_value: float  # Scale -1.0 to 1.0 (or 0.0 to 1.0)
    deterministic: bool = True
    verifier_name: str
    details: Dict[str, Any]

class DeterministicRewardEvaluator:
    """
    Computes grounded, reproducible rewards from deterministic feedback mechanisms
    (unit test execution, syntax validity, tool schema adherence, CAD geometry status).
    Never uses untrusted LLM self-evaluation as reward.
    """
    def __init__(self):
        pass

    def evaluate_code_reward(self, candidate_code: str, unit_test_code: str) -> RewardSignal:
        if not candidate_code or not candidate_code.strip():
            return RewardSignal(
                task_id="code_reward",
                reward_value=-1.0,
                verifier_name="python_exec_sandbox",
                details={"status": "empty_code"}
            )

        try:
            ast.parse(candidate_code)
        except SyntaxError as e:
            return RewardSignal(
                task_id="code_reward",
                reward_value=-0.8,
                verifier_name="ast_syntax_check",
                details={"error": f"SyntaxError: {str(e)}"}
            )

        from nexus_ai.security.sandbox import sandbox_runner
        success, error_msg = sandbox_runner.execute_and_verify(candidate_code, unit_test_code)
        if success:
            return RewardSignal(
                task_id="code_reward",
                reward_value=1.0,
                verifier_name="isolated_sandbox",
                details={"status": "all_tests_passed"}
            )
        else:
            return RewardSignal(
                task_id="code_reward",
                reward_value=0.0,
                verifier_name="isolated_sandbox",
                details={"status": "test_failed", "error": error_msg}
            )

    def evaluate_tool_reward(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        expected_tool: str,
        expected_params: Optional[Dict[str, Any]] = None
    ) -> RewardSignal:
        if tool_name != expected_tool:
            return RewardSignal(
                task_id="tool_reward",
                reward_value=0.0,
                verifier_name="tool_schema_evaluator",
                details={"status": "wrong_tool", "expected": expected_tool, "got": tool_name}
            )

        if expected_params:
            matched = all(parameters.get(k) == v for k, v in expected_params.items())
            val = 1.0 if matched else 0.5
            return RewardSignal(
                task_id="tool_reward",
                reward_value=val,
                verifier_name="tool_schema_evaluator",
                details={"matched_params": matched}
            )

        return RewardSignal(
            task_id="tool_reward",
            reward_value=1.0,
            verifier_name="tool_schema_evaluator",
            details={"status": "correct_tool"}
        )

reward_evaluator = DeterministicRewardEvaluator()
