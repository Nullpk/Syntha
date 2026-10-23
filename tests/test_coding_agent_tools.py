import os
import pytest
from nexus_ai.tools.registry import tool_registry
from nexus_ai.tools.dispatcher import tool_dispatcher
from nexus_ai.tools.schemas import ToolInvocation

@pytest.mark.asyncio
async def test_patch_file_success(tmp_path):
    test_file = tmp_path / "hello.py"
    test_file.write_text("def hello():\n    return 'world'\n", encoding="utf-8")
    
    invocation = ToolInvocation(
        tool_name="patch_file",
        arguments={
            "path": str(test_file),
            "target": "'world'",
            "replacement": "'nexus_v7'"
        }
    )
    result = await tool_dispatcher.dispatch(invocation, workspace_root=str(tmp_path), is_pre_approved=True)
    assert result.success is True
    assert test_file.read_text(encoding="utf-8") == "def hello():\n    return 'nexus_v7'\n"

@pytest.mark.asyncio
async def test_patch_file_target_not_found(tmp_path):
    test_file = tmp_path / "hello.py"
    test_file.write_text("def hello():\n    return 'world'\n", encoding="utf-8")
    
    invocation = ToolInvocation(
        tool_name="patch_file",
        arguments={
            "path": str(test_file),
            "target": "missing_token",
            "replacement": "'nexus_v7'"
        }
    )
    result = await tool_dispatcher.dispatch(invocation, workspace_root=str(tmp_path), is_pre_approved=True)
    assert result.success is False
    assert "not found in file" in result.error

@pytest.mark.asyncio
async def test_execute_code_in_sandbox(tmp_path):
    code = "import math\nprint(f'PI={math.pi}')"
    invocation = ToolInvocation(
        tool_name="execute_code",
        arguments={"code": code}
    )
    result = await tool_dispatcher.dispatch(invocation, workspace_root=str(tmp_path), is_pre_approved=True)
    assert result.success is True
    assert "PI=3.14" in result.output.get("stdout", "")

@pytest.mark.asyncio
async def test_execute_code_blocks_prohibited_module(tmp_path):
    code = "import subprocess\nsubprocess.run(['dir'])"
    invocation = ToolInvocation(
        tool_name="execute_code",
        arguments={"code": code}
    )
    result = await tool_dispatcher.dispatch(invocation, workspace_root=str(tmp_path), is_pre_approved=True)
    assert result.success is False
    assert "prohibited" in result.error.lower()
