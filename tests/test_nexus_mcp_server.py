import json
from fastapi.testclient import TestClient

from nexus_ai.forge.skill_compiler import SkillCompiler, SkillRegistry
from nexus_ai.forge.trajectories import TrajectoryRecorder
from nexus_ai.mcp import server as mcp_server
from nexus_ai.providers.base import ChatMessage, ChatRequest
from nexus_ai.providers.claude_provider import ClaudeProvider
from nexus_ai.providers.gemini_provider import GeminiProvider
from nexus_ai.providers.openai_provider import OpenAIProvider


def test_mcp_server_initialize_and_list_tools():
    init_resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp["result"]["serverInfo"]["name"] == "nexus-forge-mcp"

    tools_resp = mcp_server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert {
        "nexus_record_trajectory",
        "nexus_compile_skill",
        "nexus_list_skills",
        "nexus_list_trajectories",
    }.issubset(tool_names)


def test_mcp_server_records_trajectory_and_compiles_skill(tmp_path, monkeypatch):
    rec = TrajectoryRecorder(db_path=str(tmp_path / "traj.db"))
    reg = SkillRegistry(skills_dir=str(tmp_path / "skills"))
    comp = SkillCompiler(registry=reg)
    monkeypatch.setattr(mcp_server, "trajectory_recorder", rec)
    monkeypatch.setattr(mcp_server, "skill_registry", reg)
    monkeypatch.setattr(mcp_server, "skill_compiler", comp)

    call_resp = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "nexus_record_trajectory",
                "arguments": {
                    "objective": "Create a parametric bracket in Rhino",
                    "model_identity": "claude-sonnet-4",
                    "steps": [
                        {
                            "action": "run_python",
                            "tool_name": "rhino:run_python",
                            "parameters": {"code": "print('bracket')"},
                            "output": {"ok": True},
                            "success": True,
                        }
                    ],
                    "verification_passed": True,
                    "compile_skill": True,
                    "skill_domain": "cad",
                },
            },
        }
    )
    assert call_resp["result"]["isError"] is False
    payload = json.loads(call_resp["result"]["content"][0]["text"])
    assert payload["status"] == "recorded"
    assert payload["trajectory_status"] == "VERIFIED_SUCCESS"
    assert "compiled_skill_id" in payload

    skills_resp = mcp_server.handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "nexus_list_skills", "arguments": {}}}
    )
    skills_payload = json.loads(skills_resp["result"]["content"][0]["text"])
    assert len(skills_payload["skills"]) == 1
    assert skills_payload["skills"][0]["id"] == payload["compiled_skill_id"]


def test_import_forge_trajectory_endpoint(tmp_path, monkeypatch):
    from nexus_ai import main as main_mod
    from nexus_ai.security import auth_manager

    rec = TrajectoryRecorder(db_path=str(tmp_path / "traj_api.db"))
    reg = SkillRegistry(skills_dir=str(tmp_path / "skills_api"))
    comp = SkillCompiler(registry=reg)
    monkeypatch.setattr(main_mod, "trajectory_recorder", rec)
    monkeypatch.setattr(main_mod, "skill_registry", reg)
    monkeypatch.setattr(main_mod, "skill_compiler", comp)

    client = TestClient(main_mod.app)
    resp = client.post(
        "/forge/trajectories/import",
        headers={"X-Nexus-Token": auth_manager.token},
        json={
            "objective": "Generate lamp shade mesh",
            "model_identity": "antigravity",
            "steps": [{"action": "write_file", "tool_name": "write_file", "parameters": {"path": "lamp.py"}, "success": True}],
            "verification_passed": True,
            "compile_skill": True,
            "skill_domain": "cad",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "imported"
    assert data["trajectory"]["model_identity"] == "antigravity"
    assert data["compiled_skill"] is not None


def test_cloud_provider_models_and_claude_error(monkeypatch):
    import asyncio

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("shutil.which", lambda _: None)

    async def _run():
        claude = ClaudeProvider(api_key=None)
        claude_resp = await claude.chat(ChatRequest(model="default", messages=[ChatMessage(role="user", content="hi")]))
        assert claude_resp.model == "error"

        openai_models = {m["id"] for m in await OpenAIProvider(api_key=None).list_models()}
        assert "gpt-4o" in openai_models
        assert "gpt-6.1-sol" not in openai_models

        gemini_models = {m["id"] for m in await GeminiProvider(api_key=None).list_models()}
        assert {"gemini-4-hydrogen", "gemini-4-neon", "gemini-4-carbon", "gemini-3.8-flash", "gemini-3.5-flash-lite"} == gemini_models

    asyncio.run(_run())
