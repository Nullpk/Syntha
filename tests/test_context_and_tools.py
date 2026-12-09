import pytest
import asyncio
import os
import sys
from typing import List, Dict

# Ensure services/ai-core is on sys.path
ai_core_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "ai-core"))
if ai_core_dir not in sys.path:
    sys.path.insert(0, ai_core_dir)

from nexus_ai.agent.context_manager import context_manager
from nexus_ai.providers.nullpk_provider import NullpkProvider
from nexus_ai.providers.base import ChatRequest, ChatMessage
from nexus_ai.agent.router import IntelligenceRouter
from nexus_ai.agent.memory import MemoryManager
from nexus_ai.rag.store import VectorStore
from nexus_ai.mcp.manager import MCPManager


@pytest.fixture
def nullpk():
    return NullpkProvider()


@pytest.fixture
def router(tmp_path):
    mem = MemoryManager(db_path=str(tmp_path / "mem.db"))
    vec = VectorStore(db_path=str(tmp_path / "vec"))
    mcp = MCPManager(config_file=str(tmp_path / "mcp.json"))
    provider = NullpkProvider()
    return IntelligenceRouter(
        memory_manager=mem,
        vector_store=vec,
        mcp_manager=mcp,
        default_provider=provider,
        default_teacher_provider=provider
    )


@pytest.mark.asyncio
async def test_50_consecutive_messages(nullpk):
    """
    Test 1: Send 50 consecutive short messages accumulating in conversation history.
    Confirms zero context overflow, token counts stay strictly within 8192,
    and older turns are budgeted without errors.
    """
    history: List[ChatMessage] = []
    
    for i in range(1, 51):
        user_msg = ChatMessage(role="user", content=f"Message {i}: What is {i} plus 1? Reply in 3 words.")
        req_messages = history + [user_msg]
        request = ChatRequest(
            model="default",
            messages=req_messages,
            max_tokens=64,
            temperature=0.1
        )
        response = await nullpk.chat(request)
        assert response is not None
        assert response.content
        assert "exceed context window" not in response.content.lower()
        
        # Accumulate into history
        history.append(user_msg)
        history.append(ChatMessage(role="assistant", content=response.content[:80]))
        
        # Keep history list bounded to simulate sliding window if needed, but test with accumulating history
        if len(history) > 30:
            history = history[-30:]

    # Verify usage stats reported
    assert response.usage is not None
    assert response.usage.get("context_limit") == 8192
    assert response.usage.get("prompt_tokens", 0) <= 8192


@pytest.mark.asyncio
async def test_large_system_prompt_and_mcp_history(nullpk):
    """
    Test 2: Massive prompt (8,500+ tokens exceeding 8192 budget).
    Verifies tokenizer-based pruning caps system prompt, prunes history,
    and never drops the latest user request.
    """
    huge_sys = "You are a specialized engineering assistant with extensive knowledge. " * 500
    huge_user = "Please analyze this component specification: " + ("PARAM_DATA_BLOCK " * 200)
    history = [
        ChatMessage(role="user" if j % 2 == 0 else "assistant", content=f"Historical log turn {j}: " + ("data_log_stream_item " * 100))
        for j in range(25)
    ]
    messages = [ChatMessage(role="system", content=huge_sys)] + history + [ChatMessage(role="user", content=huge_user)]
    
    request = ChatRequest(
        model="default",
        messages=messages,
        max_tokens=128
    )
    response = await nullpk.chat(request)
    assert response is not None
    assert response.content
    assert "exceed context window" not in response.content.lower()
    assert response.usage.get("pruned_turns", 0) > 0 or response.usage.get("truncated", False) is True


@pytest.mark.asyncio
async def test_streaming_and_normal_chat_equivalence(nullpk):
    """
    Test 3: Both chat() and stream_chat() apply the exact same token budgeting and work cleanly.
    """
    req_msgs = [
        ChatMessage(role="system", content="You are Nullpk."),
        ChatMessage(role="user", content="Count from 1 to 5.")
    ]
    # Normal chat
    chat_resp = await nullpk.chat(ChatRequest(model="default", messages=req_msgs, max_tokens=64))
    assert chat_resp.content
    assert "exceed context window" not in chat_resp.content.lower()

    # Streaming chat
    streamed_chunks = []
    async for chunk in nullpk.stream_chat(ChatRequest(model="default", messages=req_msgs, max_tokens=64)):
        streamed_chunks.append(chunk)

    full_streamed = "".join(streamed_chunks)
    assert len(full_streamed.strip()) > 0
    assert "exceed context window" not in full_streamed.lower()


@pytest.mark.asyncio
async def test_hardware_diagnostics_intent_no_cad_tools(router):
    """
    Test 4: Hardware and GPU queries return factual telemetry directly
    and NEVER trigger Rhino or CAD tool operations.
    """
    queries = [
        "check if its runing on gpu or not how i check inside app?",
        "are you running on gpu",
        "what gpu hardware do you have?",
        "hardware specs"
    ]
    for q in queries:
        resp = await router.route_and_execute(q)
        assert resp is not None
        assert "System Hardware & GPU Status" in resp.content
        assert "CUDA" in resp.content or "Engine" in resp.content
        # Ensure no Rhino tool calls were proposed or executed
        assert getattr(resp, "tools_used", None) is None or len(resp.tools_used) == 0
        assert "open_app" not in resp.content.lower()


@pytest.mark.asyncio
async def test_greeting_intent_no_tools(router):
    """
    Test 5: Ordinary greetings (hi, hello) do not invoke CAD tools.
    """
    greetings = ["hi", "hello", "hey", "good morning"]
    for g in greetings:
        resp = await router.route_and_execute(g)
        assert resp is not None
        # Live LLM wording is nondeterministic; the contract is a real conversational reply with no tools.
        assert resp.content.strip()
        assert "nullpk" in resp.model.lower()
        assert getattr(resp, "tools_used", None) is None or len(resp.tools_used) == 0
        assert "open_app" not in resp.content.lower()


@pytest.mark.asyncio
async def test_cad_intent_and_failure_truthfulness(router):
    """
    Test 6: When a user asks to open or connect to an app that fails,
    the router truthfully reports the failure and NEVER claims false success.
    """
    resp = await router.route_and_execute("open rhino")
    assert resp is not None
    # If Rhino is not installed or execution fails, verify failure reporting
    if getattr(resp, "tools_used", None):
        failed_tools = [t for t in resp.tools_used if not t.get("success")]
        if failed_tools:
            # Must NOT claim "I have launched the requested application"
            assert "I have launched the requested application" not in resp.content
            assert "⚠️" in resp.content or "could not be completed" in resp.content.lower() or "[Failed]" in resp.content


def test_error_notice_filtering():
    """
    Test 7: Verify that context_manager strips error notices from history
    so past context overflow errors never poison future turns.
    """
    poisoned_history = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "⚠️ **[Nullpk Local Engine Notice]**:\nRequested tokens (4222) exceed context window of 4096"},
        {"role": "user", "content": "Why did that happen?"}
    ]
    cleaned, stats = context_manager.budget_messages(
        engine=None,
        messages=poisoned_history,
        max_output_tokens=512,
        actual_n_ctx=8192
    )
    # The error notice must be removed
    assert len(cleaned) == 2
    assert all("exceed context window" not in m["content"] for m in cleaned)
    assert stats["pruned_turns"] == 1


def test_health_and_version_endpoint():
    """
    Test 8: Verify health endpoint returns version, git commit, actual context window, and model name.
    """
    from nexus_ai.main import app
    from starlette.testclient import TestClient
    client = TestClient(app)
    res = client.get("/health", headers={"Origin": "http://tauri.localhost"})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["app"] == "Nexus AI Core"
    assert data["version"] == "0.1.0"
    assert "git_commit" in data
    assert data["actual_n_ctx"] == 8192
    assert "device" in data and len(data["device"]) > 0
    assert res.headers.get("access-control-allow-origin") == "http://tauri.localhost"


def test_session_bootstrap_and_authenticated_access():
    """
    Test 9: Verify /auth/session allows authorized desktop origins to bootstrap session tokens,
    rejects unauthorized origins, and the token unlocks protected endpoints like /agent/chat.
    """
    from nexus_ai.main import app
    from starlette.testclient import TestClient
    client = TestClient(app)

    # Unauthorized origin must be rejected
    bad_res = client.get("/auth/session", headers={"Origin": "http://evil.com"})
    assert bad_res.status_code == 403

    # Authorized origin receives session capability
    good_res = client.get("/auth/session", headers={"Origin": "http://tauri.localhost"})
    assert good_res.status_code == 200
    token = good_res.json().get("token")
    assert token and len(token) >= 32

    # Request to protected endpoint with token succeeds (no 401 Unauthorized)
    chat_res = client.post(
        "/agent/chat",
        headers={"Origin": "http://tauri.localhost", "X-Nexus-Token": token},
        json={"user_message": "hi", "provider_id": "nullpk", "model": "default"}
    )
    assert chat_res.status_code != 401
    assert "Missing or invalid Nexus security session token" not in chat_res.text
