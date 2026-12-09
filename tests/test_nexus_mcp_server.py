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


def test_forge_feedback_correct_and_wrong_dpo(tmp_path, monkeypatch):
    from nexus_ai import main as main_mod
    from nexus_ai.providers.base import ChatResponse
    from nexus_ai.security import auth_manager

    rec = TrajectoryRecorder(db_path=str(tmp_path / "traj_fb.db"))
    reg = SkillRegistry(skills_dir=str(tmp_path / "skills_fb"))
    comp = SkillCompiler(registry=reg)
    monkeypatch.setattr(main_mod, "trajectory_recorder", rec)
    monkeypatch.setattr(main_mod, "skill_registry", reg)
    monkeypatch.setattr(main_mod, "skill_compiler", comp)

    async def _fake_process_message(prompt, **kwargs):
        return ChatResponse(
            content="Created the lamp in Rhino successfully.",
            model="gemini-4-hydrogen",
            tools_used=[{"name": "rhino:run_python", "args": {"code": "print('lamp')"}, "output": {"ok": True}, "success": True}],
        )

    monkeypatch.setattr(main_mod.router, "process_message", _fake_process_message)

    client = TestClient(main_mod.app)
    r_ok = client.post(
        "/forge/feedback",
        headers={"X-Nexus-Token": auth_manager.token},
        json={
            "prompt": "What is 2+2?",
            "model_response": "4",
            "model_id": "nullpk-3b.gguf",
            "verdict": "correct",
        },
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["verdict"] == "correct"

    r_fix = client.post(
        "/forge/feedback",
        headers={"X-Nexus-Token": auth_manager.token},
        json={
            "prompt": "Create a lamp in Rhino",
            "model_response": "I cannot do that.",
            "model_id": "nullpk-3b.gguf",
            "verdict": "wrong",
            "ask_teacher": True,
            "execute_with_teacher": True,
            "auto_train": False,
            "teacher_model": "gemini-4-hydrogen",
        },
    )
    assert r_fix.status_code == 200
    body = r_fix.json()
    assert body["status"] == "corrected"
    assert body["dpo_recorded"] is True
    assert body["memory_saved"] is True
    assert body["compiled_skill_id"] is not None
    assert len(body["tools_used"]) == 1
    assert body["corrected_response"] == "Created the lamp in Rhino successfully."
    assert body["teacher_model"] == "gemini-4-hydrogen"


def test_http_mcp_client_and_manager_remote_connect(tmp_path, monkeypatch):
    import asyncio
    from nexus_ai.mcp.manager import MCPManager

    class _FakeHttpResp:
        def __init__(self, status_code, body, content_type="application/json", session_id=None):
            self.status_code = status_code
            self._body = body
            self.text = body if isinstance(body, str) else json.dumps(body)
            self.headers = {"content-type": content_type}
            if session_id:
                self.headers["mcp-session-id"] = session_id

        def json(self):
            return self._body

    class _FakeAsyncClient:
        def __init__(self, **kwargs):
            self.closed = False

        async def post(self, url, json=None, headers=None, timeout=None):
            method = (json or {}).get("method")
            req_id = (json or {}).get("id")
            if method == "initialize":
                return _FakeHttpResp(
                    200,
                    {"jsonrpc": "2.0", "id": req_id, "result": {"protocolVersion": "2024-11-05"}},
                    session_id="sess-remote-1",
                )
            if method == "tools/list":
                sse = f'data: {{"jsonrpc":"2.0","id":"{req_id}","result":{{"tools":[{{"name":"ping","description":"Ping remote"}}]}}}}\n\n'
                return _FakeHttpResp(200, sse, content_type="text/event-stream")
            if method == "tools/call":
                return _FakeHttpResp(200, {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": "pong"}]}})
            return _FakeHttpResp(200, {"jsonrpc": "2.0", "id": req_id, "result": {}})

        async def aclose(self):
            self.closed = True

    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    async def _run():
        mgr = MCPManager(config_file=str(tmp_path / "mcp_servers.json"))
        res = await mgr.connect_server(
            "nullpk",
            url="https://api.nullpk.com/mcp",
            headers={"Authorization": "Bearer test-token"},
        )
        assert res["status"] == "CONNECTED"
        assert res["transport"] == "http"
        assert res["tools_count"] == 1
        statuses = mgr.get_servers_status()
        assert statuses[0]["server_id"] == "nullpk"
        assert statuses[0]["transport"] == "http"
        assert statuses[0]["url"] == "https://api.nullpk.com/mcp"
        call_res = await mgr.execute_tool("nullpk", "ping", {})
        assert call_res["content"][0]["text"] == "pong"
        await mgr.stop_all()

    asyncio.run(_run())
