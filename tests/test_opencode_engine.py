import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from nexus_ai.agent.opencode_engine import (
    OpenCodeEngineClient, OpenCodeSession, OpenCodeCapabilityState, OpenCodeEngineError, OpenCodeErrorCode
)
from nexus_ai.agent.opencode_adapter import OpenCodeAdapter
from nexus_ai.agent.models import Task, TaskStep, TaskStepStatus, AgentEngine

@pytest.mark.asyncio
async def test_opencode_capability_detection_offline():
    client = OpenCodeEngineClient(base_url="http://127.0.0.1:40999")
    capability = await client.detect_capability()
    assert capability["reachable"] is False
    assert capability["state"] in (OpenCodeCapabilityState.NOT_INSTALLED.value, OpenCodeCapabilityState.UNAVAILABLE.value)

@pytest.mark.asyncio
async def test_opencode_capability_detection_ready(tmp_path):
    client = OpenCodeEngineClient(base_url="http://127.0.0.1:4096")
    mock_res = MagicMock()
    mock_res.status_code = 200

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_res
        cap = await client.detect_capability(workspace_root=str(tmp_path))
        assert cap["reachable"] is True
        assert cap["state"] == OpenCodeCapabilityState.READY.value

@pytest.mark.asyncio
async def test_opencode_abort_session():
    client = OpenCodeEngineClient(base_url="http://127.0.0.1:4096")
    mock_res = MagicMock()
    mock_res.status_code = 200

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_res
        aborted = await client.abort_session("ses_123")
        assert aborted is True

@pytest.mark.asyncio
async def test_opencode_adapter_create_session(tmp_path):
    adapter = OpenCodeAdapter()
    task = Task(
        objective="Repair test failure",
        workspace_root=str(tmp_path),
        agent_engine=AgentEngine.OPENCODE
    )

    with patch.object(adapter.client, "create_session", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = {"id": "ses_opencode_99", "directory": str(tmp_path)}
        session_id = await adapter.create_session(task)
        assert session_id == "ses_opencode_99"
        assert task.engine_session_id == "ses_opencode_99"

@pytest.mark.asyncio
async def test_opencode_adapter_execute_step(tmp_path):
    adapter = OpenCodeAdapter()
    task = Task(
        objective="Repair test failure",
        workspace_root=str(tmp_path),
        agent_engine=AgentEngine.OPENCODE,
        engine_session_id="ses_opencode_99"
    )
    step = TaskStep(task_id=task.id, sequence_num=1, name="Fix defect", description="Fix add in calc.py")

    with patch.object(adapter.client, "send_prompt", new_callable=AsyncMock) as mock_prompt, \
         patch.object(adapter.client, "get_session_diff", new_callable=AsyncMock) as mock_diff:
        mock_prompt.return_value = {"reply": "Fixed bug in calc.py"}
        mock_diff.return_value = [{"file": "calc.py", "patch": "+ def add"}]

        executed = await adapter.execute_step(task, step)
        assert executed.status == TaskStepStatus.COMPLETED
        assert len(executed.tool_results) == 1
        assert executed.tool_results[0].success is True
        assert "Fixed bug" in executed.tool_results[0].output["reply"]

@pytest.mark.asyncio
async def test_opencode_adapter_security_rejection():
    adapter = OpenCodeAdapter()
    task = Task(
        objective="Security test",
        workspace_root=None,
        agent_engine=AgentEngine.OPENCODE
    )
    with pytest.raises(OpenCodeEngineError) as exc_info:
        await adapter.create_session(task)
    assert exc_info.value.error_code == OpenCodeErrorCode.WORKSPACE_INVALID

@pytest.mark.asyncio
async def test_opencode_reconcile_session(tmp_path):
    adapter = OpenCodeAdapter()
    task = Task(
        objective="Recovery test",
        workspace_root=str(tmp_path),
        agent_engine=AgentEngine.OPENCODE,
        engine_session_id="ses_missing"
    )
    with patch.object(adapter.client, "get_session", new_callable=AsyncMock) as mock_get:
        mock_get.side_effect = OpenCodeEngineError("Not found", error_code=OpenCodeErrorCode.SESSION_LOST)
        rec = await adapter.reconcile_session(task)
        assert rec["status"] == "LOST"
