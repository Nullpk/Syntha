import os
import json
import pytest
import tempfile
import shutil
from typing import List, Dict, Any, AsyncIterable

from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse
from nexus_ai.agent.models import (
    Task, TaskStatus, TaskStepStatus, TaskExecutionMode,
    VerificationRule
)
from nexus_ai.agent.checkpoints import CheckpointManager
from nexus_ai.agent.orchestrator import AgentOrchestrator
from nexus_ai.agent.verifier import OutcomeVerifier
from nexus_ai.tools.schemas import ToolDefinition, ToolInvocation, ToolResult, ToolParameter
from nexus_ai.tools.registry import ToolRegistry
from nexus_ai.tools.dispatcher import ToolDispatcher, ApprovalRequiredException
from nexus_ai.security.policy import ExecutionPolicy, PermissionTier, AgentExecutionMode

class MockAgentLLM(LLMProvider):
    def __init__(self):
        self.call_count = 0

    @property
    def id(self) -> str:
        return "mock_llm"

    @property
    def name(self) -> str:
        return "Mock LLM"

    def supports_tools(self) -> bool:
        return True

    async def list_models(self) -> List[Dict[str, Any]]:
        return [{"id": "mock_llm", "name": "Mock LLM", "provider": self.id}]

    async def chat(self, request: ChatRequest) -> ChatResponse:
        self.call_count += 1
        prompt = request.messages[-1].content
        
        # Planner response
        if "Break down the user's objective" in request.messages[0].content:
            plan = [
                {"step_name": "Create Output File", "description": "Write greetings to output.txt"}
            ]
            return ChatResponse(content=json.dumps(plan), model=self.id)

        # Step executor response: proposing write_file tool
        if "Create Output File" in prompt:
            tool_proposal = {
                "tool_calls": [
                    {
                        "tool_name": "write_file",
                        "arguments": {"path": "output.txt", "content": "Hello Autonomous Nexus!"}
                    }
                ]
            }
            return ChatResponse(content=json.dumps(tool_proposal), model=self.id)

        return ChatResponse(content='{"tool_calls": [], "summary": "Done"}', model=self.id)

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        yield "mock"

@pytest.fixture
def workspace_dir():
    temp_dir = tempfile.mkdtemp(prefix="nexus_test_agent_")
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)

@pytest.mark.asyncio
async def test_agent_task_lifecycle_and_verification(workspace_dir):
    # Setup isolated checkpoint DB
    db_path = os.path.join(workspace_dir, "test_tasks.db")
    ckpts = CheckpointManager(db_path=db_path)
    mock_provider = MockAgentLLM()
    orchestrator = AgentOrchestrator(mock_provider, ckpts)

    # 1. Create task
    task = await orchestrator.create_task(
        objective="Create output.txt with greetings",
        workspace_root=workspace_dir,
        model="mock_llm",
        mode="AUTONOMOUS_SCOPED"
    )
    assert task.status == TaskStatus.CREATED
    assert task.id.startswith("task_")

    # 2. Plan task
    task = await orchestrator.plan_task(task.id)
    assert task.status == TaskStatus.READY
    assert len(task.steps) == 1
    assert task.steps[0].name == "Create Output File"

    # Add strict verification rule to step
    task.steps[0].verification_rules.append(
        VerificationRule(
            rule_type="file_exists",
            parameters={"path": "output.txt", "min_bytes": 5}
        )
    )
    task.steps[0].verification_rules.append(
        VerificationRule(
            rule_type="file_contains",
            parameters={"path": "output.txt", "substring": "Hello Autonomous Nexus!"}
        )
    )
    ckpts.save_task(task)

    # 3. Execute task to verified completion
    completed_task = await orchestrator.run_task(task.id)
    assert completed_task.status == TaskStatus.COMPLETED
    assert completed_task.current_step_index == 1
    assert completed_task.steps[0].status == TaskStepStatus.COMPLETED

    # 4. Verify file was actually created on disk with exact content
    created_file = os.path.join(workspace_dir, "output.txt")
    assert os.path.exists(created_file)
    with open(created_file, "r", encoding="utf-8") as f:
        content = f.read()
    assert content == "Hello Autonomous Nexus!"

    # 5. Verify checkpointing
    saved = ckpts.get_task(task.id)
    assert saved is not None
    assert saved.status == TaskStatus.COMPLETED
    latest_ckpt = ckpts.get_latest_checkpoint(task.id)
    assert latest_ckpt is not None

@pytest.mark.asyncio
async def test_outcome_verifier_detects_missing_file(workspace_dir):
    verifier = OutcomeVerifier()
    from nexus_ai.agent.models import TaskStep

    step = TaskStep(
        task_id="t1",
        sequence_num=1,
        name="Check non-existent file",
        description="Verify",
        verification_rules=[
            VerificationRule(
                rule_type="file_exists",
                parameters={"path": "does_not_exist.txt"}
            )
        ]
    )

    results = verifier.verify_step(step, workspace_root=workspace_dir)
    assert len(results) == 1
    assert results[0].passed is False

@pytest.mark.asyncio
async def test_tool_dispatcher_approval_requirement(workspace_dir):
    registry = ToolRegistry()
    dispatcher = ToolDispatcher(registry)

    # Policy requiring approval for SENSITIVE tier
    policy = ExecutionPolicy(auto_approve_tiers=[PermissionTier.READ_ONLY])

    invocation = ToolInvocation(
        tool_name="run_command",
        arguments={"command": "echo test"},
        task_id="task_1"
    )

    # Calling sensitive run_command should raise ApprovalRequiredException
    with pytest.raises(ApprovalRequiredException):
        await dispatcher.dispatch(invocation, policy=policy, workspace_root=workspace_dir)

    # When pre-approved, it executes successfully
    result = await dispatcher.dispatch(
        invocation, policy=policy, workspace_root=workspace_dir, is_pre_approved=True
    )
    assert result.success is True
    assert result.verified is True
