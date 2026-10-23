import pytest
import os
import json
from nexus_ai.agent.runtime import AgentRuntime
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse

class MockAutonomousCodingProvider(LLMProvider):
    """
    Simulates a coding model / engine that produces valid tool calls
    to modify code, run tests, and verify outcomes in a workspace.
    """
    def __init__(self):
        self.call_count = 0

    @property
    def id(self) -> str:
        return "mock-coder"

    @property
    def name(self) -> str:
        return "Mock Autonomous Coder"

    def supports_tools(self) -> bool:
        return True

    async def list_models(self):
        return [{"id": "mock-coder-v1", "name": "Mock Coder"}]

    async def chat(self, request: ChatRequest) -> ChatResponse:
        self.call_count += 1
        prompt = " ".join(str(m.content) for m in request.messages)

        # Call 1: Planning phase
        if self.call_count == 1:
            plan = [
                {
                    "step_name": "Create calculator module",
                    "description": "Create calculator.py with an add function",
                    "success_criteria": "calculator.py exists and defines add",
                    "verification_rules": [
                        {"rule_type": "file_exists", "parameters": {"path": "calculator.py"}},
                        {"rule_type": "file_contains", "parameters": {"path": "calculator.py", "substring": "def add"}}
                    ]
                }
            ]
            return ChatResponse(content=json.dumps(plan), model=request.model)

        # Call 2: Execution Tool Call
        if self.call_count == 2:
            decision = {
                "type": "TOOL_CALL",
                "reasoning": "Writing calculator.py implementation",
                "tool_calls": [
                    {
                        "tool_name": "write_file",
                        "arguments": {
                            "path": "calculator.py",
                            "content": "def add(a, b):\n    return a + b\n"
                        }
                    }
                ]
            }
            return ChatResponse(content=json.dumps(decision), model=request.model)

        # Call 3+: Completion
        decision = {
            "type": "FINAL_ANSWER",
            "reasoning": "calculator.py created and validated",
            "proposed_result": "calculator.py is ready for verification"
        }
        return ChatResponse(content=json.dumps(decision), model=request.model)

    async def stream_chat(self, request: ChatRequest):
        res = await self.chat(request)
        yield res.content

@pytest.mark.asyncio
async def test_autonomous_coding_mission_end_to_end(tmp_path):
    """
    End-to-end integration test verifying that Nexus can autonomously:
    1. Bind to a repository/workspace root.
    2. Plan structured coding steps with verification contracts.
    3. Execute file modifications and code execution.
    4. Pass outcome verification and reach COMPLETED status with evidence.
    """
    workspace = str(tmp_path)
    mock_provider = MockAutonomousCodingProvider()
    runtime = AgentRuntime(default_provider=mock_provider)

    task = await runtime.create_task(
        objective="Create calculator module and verify it with automated assertions",
        workspace_root=workspace,
        model="mock-coder-v1",
        mode="AUTONOMOUS",
        provider=mock_provider
    )

    completed_task = await runtime.run_task(task.id)

    assert completed_task.status.value in ("COMPLETED", "VERIFIED_SUCCESS"), (
        f"Task status: {completed_task.status.value}, error: {completed_task.error}, "
        f"steps: {[(s.name, s.status, s.error, [tr.success for tr in s.tool_results]) for s in completed_task.steps]}"
    )
    
    # Assert physical file was created in workspace
    created_file = os.path.join(workspace, "calculator.py")
    assert os.path.exists(created_file)
    with open(created_file, "r") as f:
        content = f.read()
    assert "def add(a, b):" in content
