import os
import sys
import pytest
import asyncio

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "ai-core")))

from nexus_ai.automation.computer import ComputerControl
from nexus_ai.security.policy import SecurityPolicy
from nexus_ai.security.permissions import PermissionManager, ExecutionMode

@pytest.mark.asyncio
async def test_computer_safe_command_execution(tmp_path):
    workspace = str(tmp_path)
    policy = SecurityPolicy(allowed_workspaces=[workspace])
    computer = ComputerControl(policy=policy)

    # Simple echo command
    res = await computer.execute_shell("echo nexus_security_test", cwd=workspace)
    assert res["status"] == "success"
    assert "nexus_security_test" in res["stdout"]
    assert res["exit_code"] == 0
    assert "duration_ms" in res

@pytest.mark.asyncio
async def test_computer_unauthorized_working_directory(tmp_path):
    workspace = str(tmp_path / "authorized")
    unauthorized = str(tmp_path / "forbidden")
    os.makedirs(workspace, exist_ok=True)
    os.makedirs(unauthorized, exist_ok=True)

    policy = SecurityPolicy(allowed_workspaces=[workspace])
    computer = ComputerControl(policy=policy)

    res = await computer.execute_shell("echo test", cwd=unauthorized)
    assert res["status"] == "error"
    assert "outside authorized workspaces" in res["error"]

@pytest.mark.asyncio
async def test_computer_command_timeout(tmp_path):
    workspace = str(tmp_path)
    policy = SecurityPolicy(allowed_workspaces=[workspace])
    computer = ComputerControl(policy=policy)

    # Command that exceeds timeout
    cmd = "python -c \"import time; time.sleep(5)\""
    res = await computer.execute_shell(cmd, cwd=workspace, timeout=0.5, mode=ExecutionMode.AUTONOMOUS_SCOPED)
    assert res["status"] == "timeout"
    assert "timed out" in res["stderr"]

@pytest.mark.asyncio
async def test_computer_file_operations_bounded(tmp_path):
    workspace = str(tmp_path)
    policy = SecurityPolicy(allowed_workspaces=[workspace])
    computer = ComputerControl(policy=policy)

    target_file = os.path.join(workspace, "sub", "test.txt")

    # Write file safely
    write_res = await computer.write_file(target_file, "Hello Nexus OS")
    assert write_res["status"] == "success"
    assert os.path.exists(target_file)

    # Read file safely
    read_res = await computer.read_file(target_file)
    assert read_res["status"] == "success"
    assert read_res["content"] == "Hello Nexus OS"

    # Reject traversal read
    traversal_path = os.path.join(workspace, "..", "evil.txt")
    reject_res = await computer.read_file(traversal_path)
    assert reject_res["status"] == "error"
    assert "outside authorized workspaces" in reject_res["error"]
