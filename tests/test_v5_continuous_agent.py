import os
import json
import pytest
import tempfile
import shutil
import time
from typing import List, Dict, Any, AsyncIterable

from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse
from nexus_ai.agent.models import (
    Task, TaskStatus, TaskStep, TaskStepStatus, TaskExecutionMode,
    VerificationRule, AgentDecision, AgentDecisionType
)
from nexus_ai.agent.checkpoints import CheckpointManager
from nexus_ai.agent.orchestrator import AgentOrchestrator
from nexus_ai.agent.verifier import OutcomeVerifier, VerificationStatus
from nexus_ai.agent.events import event_bus, AgentEvent
from nexus_ai.tools.schemas import ToolInvocation, ToolResult
from nexus_ai.tools.registry import tool_registry
from nexus_ai.tools.dispatcher import ToolDispatcher


class MultiTurnScriptedLLM(LLMProvider):
    """
    Simulates a multi-turn autonomous LLM agent that inspects recent observations
    and issues sequential tool calls, corrections, or final answers.
    """
    def __init__(self, script: List[Dict[str, Any]]):
        self.script = script
        self.call_count = 0

    @property
    def id(self) -> str:
        return "scripted_llm"

    @property
    def name(self) -> str:
        return "Scripted Multi-Turn LLM"

    def supports_tools(self) -> bool:
        return True

    async def list_models(self) -> List[Dict[str, Any]]:
        return [{"id": "scripted_llm", "name": "Scripted LLM", "provider": self.id}]

    async def chat(self, request: ChatRequest) -> ChatResponse:
        self.call_count += 1
        prompt = request.messages[-1].content

        # Planner prompt breakdown
        if "Break down the user's objective" in request.messages[0].content:
            plan = [
                {"step_name": "Implement and Test Calculator", "description": "Write code, write tests, execute and verify."}
            ]
            return ChatResponse(content=json.dumps(plan), model=self.id)

        # Return next scripted response or fallback
        if self.script:
            next_resp = self.script.pop(0)
            return ChatResponse(content=json.dumps(next_resp), model=self.id)

        return ChatResponse(content='{"type": "FINAL_ANSWER", "reasoning": "Finished"}', model=self.id)

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        yield "scripted"


@pytest.fixture
def temp_workspace():
    td = tempfile.mkdtemp(prefix="nexus_v5_test_")
    yield td
    shutil.rmtree(td, ignore_errors=True)


@pytest.mark.asyncio
async def test_continuous_multi_turn_tool_feedback_loop(temp_workspace):
    """
    Test 1: Full multi-turn observation-action continuous loop.
    Turn 1: Model creates calc.py via write_file.
    Turn 2: Model observes calc.py success, writes test_calc.py via write_file.
    Turn 3: Model observes test file success, decides FINAL_ANSWER.
    Verification verifies disk artifacts and task completes with verified status.
    """
    script = [
        # Turn 1: Write calc.py
        {
            "type": "TOOL_CALL",
            "reasoning": "Create core calculator module",
            "tool_calls": [
                {
                    "tool_name": "write_file",
                    "arguments": {
                        "path": "calc.py",
                        "content": "def add(a, b):\n    return a + b\n"
                    }
                }
            ]
        },
        # Turn 2: Write test_calc.py
        {
            "type": "TOOL_CALL",
            "reasoning": "Create unit test for calculator",
            "tool_calls": [
                {
                    "tool_name": "write_file",
                    "arguments": {
                        "path": "test_calc.py",
                        "content": "from calc import add\ndef test_add():\n    assert add(2, 3) == 5\n"
                    }
                }
            ]
        },
        # Turn 3: Final answer
        {
            "type": "FINAL_ANSWER",
            "reasoning": "Both calculator and tests are created and ready for verification",
            "proposed_result": "Calculator and unit test successfully generated."
        }
    ]

    mock_llm = MultiTurnScriptedLLM(script)
    db_path = os.path.join(temp_workspace, "tasks.db")
    ckpts = CheckpointManager(db_path=db_path)
    orchestrator = AgentOrchestrator(mock_llm, ckpts)

    task = await orchestrator.create_task(
        objective="Create a verified python calculator and unit test",
        workspace_root=temp_workspace,
        model="scripted_llm"
    )

    task = await orchestrator.plan_task(task.id)
    assert task.status == TaskStatus.READY

    completed_task = await orchestrator.run_task(task.id)

    # Verify task completed
    assert completed_task.status == TaskStatus.COMPLETED, f"Task status was {completed_task.status}, error: {completed_task.error}, step errors: {[(s.name, s.status, s.error) for s in completed_task.steps]}"
    assert completed_task.final_result is not None
    assert "Evidence:" in completed_task.final_result

    # Verify observations were recorded
    assert len(completed_task.observations) >= 2
    obs_tools = [o.tool_name for o in completed_task.observations]
    assert "write_file" in obs_tools

    # Verify files exist on disk with valid Python content
    calc_file = os.path.join(temp_workspace, "calc.py")
    test_file = os.path.join(temp_workspace, "test_calc.py")
    assert os.path.exists(calc_file)
    assert os.path.exists(test_file)
    with open(calc_file, "r") as f:
        assert "def add(a, b):" in f.read()


@pytest.mark.asyncio
async def test_tool_error_self_correction(temp_workspace):
    """
    Test 2: Agent receives error feedback from a tool execution,
    adapts its decision, and self-corrects with a working action.
    """
    script = [
        # Turn 1: Try writing to an invalid path or failing command
        {
            "type": "TOOL_CALL",
            "reasoning": "Attempt write",
            "tool_calls": [
                {
                    "tool_name": "write_file",
                    "arguments": {
                        "path": "module.py",
                        "content": "def broken():\n   syntax error here !!!"
                    }
                }
            ]
        },
        # Turn 2: Self-correct after error observation
        {
            "type": "TOOL_CALL",
            "reasoning": "Fix syntax error with correct python implementation",
            "tool_calls": [
                {
                    "tool_name": "write_file",
                    "arguments": {
                        "path": "module.py",
                        "content": "def working():\n    return 42\n"
                    }
                }
            ]
        },
        # Turn 3: Complete
        {
            "type": "FINAL_ANSWER",
            "reasoning": "Corrected module written and verified",
            "proposed_result": "Valid python module written."
        }
    ]

    mock_llm = MultiTurnScriptedLLM(script)
    db_path = os.path.join(temp_workspace, "tasks.db")
    ckpts = CheckpointManager(db_path=db_path)
    orchestrator = AgentOrchestrator(mock_llm, ckpts)

    task = await orchestrator.create_task(
        objective="Write working python module",
        workspace_root=temp_workspace,
        model="scripted_llm"
    )
    task = await orchestrator.plan_task(task.id)
    completed_task = await orchestrator.run_task(task.id)

    assert completed_task.status == TaskStatus.COMPLETED
    mod_path = os.path.join(temp_workspace, "module.py")
    assert os.path.exists(mod_path)
    with open(mod_path, "r") as f:
        assert "def working():" in f.read()


@pytest.mark.asyncio
async def test_unverified_task_rejection(temp_workspace):
    """
    Test 3: If an agent claims completion without fulfilling verification criteria,
    the task must NOT be marked COMPLETED.
    """
    script = [
        # Model immediately claims final answer without creating any artifact or running tools
        {
            "type": "FINAL_ANSWER",
            "reasoning": "Claiming I did it without doing anything",
            "proposed_result": "Everything is done!"
        }
    ]

    mock_llm = MultiTurnScriptedLLM(script)
    db_path = os.path.join(temp_workspace, "tasks.db")
    ckpts = CheckpointManager(db_path=db_path)
    orchestrator = AgentOrchestrator(mock_llm, ckpts)

    task = await orchestrator.create_task(
        objective="Create critical file",
        workspace_root=temp_workspace,
        model="scripted_llm"
    )
    task = await orchestrator.plan_task(task.id)
    # Add strict rule that file must exist
    task.steps[0].verification_rules.append(
        VerificationRule(rule_type="file_exists", parameters={"path": "critical.txt", "min_bytes": 1})
    )
    ckpts.save_task(task)

    result_task = await orchestrator.run_task(task.id)
    # Must NOT be COMPLETED because verification failed
    assert result_task.status != TaskStatus.COMPLETED


@pytest.mark.asyncio
async def test_pause_resume_and_event_replay(temp_workspace):
    """
    Test 4: Pausing a task, resuming it safely, and replaying events from event_bus.
    """
    db_path = os.path.join(temp_workspace, "tasks.db")
    ckpts = CheckpointManager(db_path=db_path)
    mock_llm = MultiTurnScriptedLLM([
        {
            "type": "TOOL_CALL",
            "reasoning": "Perform operation upon resume",
            "tool_calls": [
                {
                    "tool_name": "write_file",
                    "arguments": {"path": "resumed.txt", "content": "Resumed work complete"}
                }
            ]
        },
        {
            "type": "FINAL_ANSWER",
            "reasoning": "Resumed and finished work successfully",
            "proposed_result": "Success"
        }
    ])
    orchestrator = AgentOrchestrator(mock_llm, ckpts)

    task = await orchestrator.create_task(
        objective="Multi-phase task",
        workspace_root=temp_workspace,
        model="scripted_llm"
    )
    task = await orchestrator.plan_task(task.id)

    # Pause task
    paused_task = await orchestrator.pause_task(task.id)
    assert paused_task.status == TaskStatus.PAUSED

    # Resume task
    resumed_task = await orchestrator.resume_task(task.id)
    assert resumed_task.status == TaskStatus.COMPLETED

    # Verify event stream sequence replay
    events = event_bus.get_events(task.id, since_seq=0)
    assert len(events) >= 2
    assert events[0].sequence_number == 1
    assert any(e.event_type == "task_paused" for e in events)
    assert any(e.event_type == "task_resumed" for e in events)


@pytest.mark.asyncio
async def test_startup_interruption_recovery(temp_workspace):
    """
    Test 5: CheckpointManager recovers interrupted tasks on system restart.
    """
    db_path = os.path.join(temp_workspace, "tasks.db")
    ckpts = CheckpointManager(db_path=db_path)
    mock_llm = MultiTurnScriptedLLM([])
    orchestrator = AgentOrchestrator(mock_llm, ckpts)

    task = await orchestrator.create_task(
        objective="Task running during power failure",
        workspace_root=temp_workspace,
        model="scripted_llm"
    )
    task.status = TaskStatus.EXECUTING_TOOL
    ckpts.save_task(task)

    # Simulate restart recovery
    recovered = ckpts.recover_interrupted_tasks()
    assert len(recovered) >= 1

    loaded = ckpts.get_task(task.id)
    assert loaded.status == TaskStatus.INTERRUPTED
    assert "interrupted" in loaded.error.lower()


@pytest.mark.asyncio
async def test_teacher_escalation_in_continuous_loop(temp_workspace):
    """
    Test 6: Model requests teacher assistance, teacher observation is injected,
    and task execution proceeds without terminating the loop.
    """
    script = [
        # Turn 1: Request teacher help
        {
            "type": "REQUEST_TEACHER",
            "reasoning": "Need advice on best practices for data structure",
            "teacher_request": "What format should the config file be?"
        },
        # Turn 2: After receiving teacher guidance observation, execute file write
        {
            "type": "TOOL_CALL",
            "reasoning": "Create config based on teacher advice",
            "tool_calls": [
                {
                    "tool_name": "write_file",
                    "arguments": {
                        "path": "config.json",
                        "content": json.dumps({"environment": "production", "debug": False})
                    }
                }
            ]
        },
        # Turn 3: Finish
        {
            "type": "FINAL_ANSWER",
            "reasoning": "Configuration generated and validated",
            "proposed_result": "Production configuration verified."
        }
    ]

    mock_llm = MultiTurnScriptedLLM(script)
    db_path = os.path.join(temp_workspace, "tasks.db")
    ckpts = CheckpointManager(db_path=db_path)
    orchestrator = AgentOrchestrator(mock_llm, ckpts)

    task = await orchestrator.create_task(
        objective="Create configuration file with teacher assistance",
        workspace_root=temp_workspace,
        model="scripted_llm"
    )
    task = await orchestrator.plan_task(task.id)
    completed_task = await orchestrator.run_task(task.id)

    assert completed_task.status == TaskStatus.COMPLETED
    cfg_path = os.path.join(temp_workspace, "config.json")
    assert os.path.exists(cfg_path)
