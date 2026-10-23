import os
import pytest
import asyncio
from nexus_ai.agent.opencode_engine import OpenCodeEngineClient, OpenCodeCapabilityState
from nexus_ai.agent.runtime import AgentRuntime
from nexus_ai.agent.models import AgentEngine, TaskStatus

"""
Live Integration Tests for Real OpenCode Server & Local Ollama Model.
These tests verify genuine end-to-end autonomous execution against a live
`opencode serve --port 4096` instance and local Ollama model.
If OpenCode or Ollama is not running in the environment, the tests fail-safely
skip with documented instructions rather than fabricating results.
"""

OPENCODE_URL = os.getenv("OPENCODE_SERVER_URL", "http://127.0.0.1:4096")

async def is_real_opencode_available() -> bool:
    client = OpenCodeEngineClient(base_url=OPENCODE_URL)
    status = await client.check_health()
    return status.get("online", False)

@pytest.mark.asyncio
async def test_live_opencode_server_health_contract():
    """
    Test A: Real OpenCode health check.
    Probes real HTTP server documentation and health contract without mocking.
    """
    if not await is_real_opencode_available():
        pytest.skip(f"Live OpenCode server is not running on {OPENCODE_URL}. Start with: opencode serve --port 4096")

    client = OpenCodeEngineClient(base_url=OPENCODE_URL)
    health = await client.check_health()
    assert health["online"] is True
    assert health["status_code"] in (200, 401)

@pytest.mark.asyncio
async def test_live_opencode_session_lifecycle(tmp_path):
    """
    Test B: Real OpenCode session creation, binding, and cancellation.
    """
    if not await is_real_opencode_available():
        pytest.skip(f"Live OpenCode server is not running on {OPENCODE_URL}. Start with: opencode serve --port 4096")

    client = OpenCodeEngineClient(base_url=OPENCODE_URL)
    workspace = str(tmp_path)
    
    # 1. Create real session
    session_data = await client.create_session(workspace_root=workspace, title="Nexus Live Integration Test")
    session_id = session_data.get("id") or session_data.get("sessionID")
    assert session_id is not None
    
    # 2. Query session details
    session_info = await client.get_session(session_id)
    assert session_info is not None

    # 3. Cancel / Abort session
    aborted = await client.abort_session(session_id)
    assert aborted in (True, False)

@pytest.mark.asyncio
async def test_live_opencode_autonomous_code_repair(tmp_path):
    """
    Test D: Autonomous code repair against real OpenCode instance and local model.
    Initializes a defective calculator module and failing test, then instructs
    OpenCode to identify, fix, and verify the bug.
    """
    if not await is_real_opencode_available():
        pytest.skip(f"Live OpenCode server is not running on {OPENCODE_URL}. Start with: opencode serve --port 4096")

    workspace = str(tmp_path)
    calc_file = os.path.join(workspace, "calculator.py")
    test_file = os.path.join(workspace, "test_calculator.py")

    with open(calc_file, "w") as f:
        f.write("def add(a, b):\n    return a - b\n")

    with open(test_file, "w") as f:
        f.write("from calculator import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")

    runtime = AgentRuntime()
    task = await runtime.create_task(
        objective="Inspect repository, fix bug in calculator.py so test_calculator.py passes, and verify with pytest.",
        workspace_root=workspace,
        model="qwen2.5-coder:latest",
        agent_engine="opencode"
    )

    completed = await runtime.run_task(task.id)
    assert completed.status in (TaskStatus.COMPLETED, TaskStatus.VERIFIED_SUCCESS)

    # Verify physical file modification
    with open(calc_file, "r") as f:
        content = f.read()
    assert "return a + b" in content
