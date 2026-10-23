import os
import pytest
import asyncio
from nexus_ai.agent.verifier import OutcomeVerifier, outcome_verifier, VerificationStatus
from nexus_ai.agent.models import (
    Task, TaskStep, TaskStepStatus, TaskStatus, VerificationRule
)
from nexus_ai.agent.orchestrator import AgentOrchestrator
from nexus_ai.agent.checkpoints import CheckpointManager
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse


class MockRepairProvider(LLMProvider):
    """
    Mock provider for orchestrator self-repair testing.
    On the first repair pass, it fixes the bug in calculator.py.
    """
    def __init__(self, workspace_root: str):
        self.workspace_root = workspace_root
        self.call_count = 0

    @property
    def id(self) -> str:
        return "mock-repair"

    @property
    def name(self) -> str:
        return "Mock Repair Provider"

    async def list_models(self):
        return []

    async def chat(self, request: ChatRequest) -> ChatResponse:
        import json
        self.call_count += 1
        is_plan = any("planner" in m.content.lower() or "create a plan" in m.content.lower() for m in request.messages)
        if is_plan:
            plan_json = json.dumps([
                {
                    "name": "Inspect code",
                    "description": "Inspect calculator.py",
                    "assigned_specialist": "developer",
                    "verification_rules": []
                }
            ])
            return ChatResponse(content=plan_json, model="mock-repair")

        calc_path = os.path.join(self.workspace_root, "calculator.py")
        has_observed = any("[SUCCESS]" in m.content or "[FAILED]" in m.content for m in request.messages)

        if not has_observed:
            # Emit tool call to inspect file
            tool_call_decision = json.dumps({
                "type": "TOOL_CALL",
                "reasoning": "Inspect calculator.py before proposing changes",
                "tool_calls": [
                    {
                        "tool_name": "read_file",
                        "arguments": {"path": "calculator.py"}
                    }
                ]
            })
            return ChatResponse(content=tool_call_decision, model="mock-repair")

        # Fix bug on repair call (when repair step is executing)
        if self.call_count >= 3:
            with open(calc_path, "w") as f:
                f.write("def add(a, b):\n    return a + b\n")

        decision = json.dumps({
            "type": "FINAL_ANSWER",
            "reasoning": "Step work completed",
            "proposed_result": "Updated workspace files"
        })
        return ChatResponse(content=decision, model="mock-repair")

    async def stream_chat(self, request: ChatRequest):
        yield "Fixed"

    def supports_tools(self) -> bool:
        return False


def test_outcome_verifier_real_pytest_pass(tmp_path):
    """Tests OutcomeVerifier with real passing pytest suite."""
    workspace = str(tmp_path)
    calc_file = os.path.join(workspace, "calc.py")
    test_file = os.path.join(workspace, "test_calc.py")

    with open(calc_file, "w") as f:
        f.write("def multiply(x, y):\n    return x * y\n")

    with open(test_file, "w") as f:
        f.write("from calc import multiply\n\ndef test_multiply():\n    assert multiply(3, 4) == 12\n")

    verifier = OutcomeVerifier()
    res = verifier.execute_workspace_tests(workspace, test_file="test_calc.py")
    assert res["passed"] is True
    assert res["exit_code"] == 0
    assert "1 passed" in res["stdout"]

    rule = VerificationRule(
        rule_type="pytest",
        parameters={"test_file": "test_calc.py"},
        description="Ensure calculator unit tests pass"
    )
    v_res = verifier._check_rule(rule, workspace)
    assert v_res.passed is True


def test_outcome_verifier_real_pytest_fail(tmp_path):
    """Tests OutcomeVerifier truthfully reporting failing pytest suite."""
    workspace = str(tmp_path)
    calc_file = os.path.join(workspace, "calc.py")
    test_file = os.path.join(workspace, "test_calc.py")

    with open(calc_file, "w") as f:
        f.write("def multiply(x, y):\n    return x + y\n") # BUG

    with open(test_file, "w") as f:
        f.write("from calc import multiply\n\ndef test_multiply():\n    assert multiply(3, 4) == 12\n")

    verifier = OutcomeVerifier()
    res = verifier.execute_workspace_tests(workspace, test_file="test_calc.py")
    assert res["passed"] is False
    assert res["exit_code"] != 0
    assert "FAILED" in res["stdout"]

    rule = VerificationRule(
        rule_type="pytest",
        parameters={"test_file": "test_calc.py"},
        description="Ensure calculator unit tests pass"
    )
    v_res = verifier._check_rule(rule, workspace)
    assert v_res.passed is False
    assert "Failures:" in v_res.evidence


@pytest.mark.asyncio
async def test_orchestrator_bounded_self_repair(tmp_path):
    """
    Tests that AgentOrchestrator initiates self-repair when tests fail,
    executes repair step, and transitions to COMPLETED once tests pass.
    """
    workspace = str(tmp_path)
    calc_file = os.path.join(workspace, "calculator.py")
    test_file = os.path.join(workspace, "test_calculator.py")

    # Start with broken code
    with open(calc_file, "w") as f:
        f.write("def add(a, b):\n    return a - b\n")

    with open(test_file, "w") as f:
        f.write("from calculator import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")

    provider = MockRepairProvider(workspace)
    checkpoints = CheckpointManager(db_path=str(tmp_path / "checkpoints.db"))
    orchestrator = AgentOrchestrator(provider=provider, checkpoints=checkpoints)

    task = await orchestrator.create_task(
        objective="Fix calculator add function so pytest passes",
        workspace_root=workspace,
        model="mock-repair"
    )
    # Configure final verification rule requiring pytest to pass
    task.final_verification_rules.append(VerificationRule(
        rule_type="pytest",
        parameters={"test_file": "test_calculator.py"},
        description="Verify test_calculator.py passes"
    ))
    # Give initial step that does not fix code
    step1 = TaskStep(
        task_id=task.id,
        sequence_num=1,
        name="Initial pass",
        description="Read file",
        status=TaskStepStatus.PENDING
    )
    task.steps = [step1]
    task.status = TaskStatus.READY
    checkpoints.save_task(task)

    # Run task
    completed_task = await orchestrator.run_task(task.id)

    assert completed_task.repair_attempts >= 1
    assert completed_task.status == TaskStatus.COMPLETED
    assert "Task verified successfully" in completed_task.final_result
