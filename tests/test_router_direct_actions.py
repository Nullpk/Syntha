import pytest
from nexus_ai.agent.router import IntelligenceRouter, UserIntent

def test_extract_url_from_message():
    router = IntelligenceRouter(
        default_provider=None,
        vector_store=None,
        mcp_manager=None,
        memory_manager=None
    )

    assert router._extract_url_from_message("open nullpk.com") == "https://nullpk.com"
    assert router._extract_url_from_message("browse https://duckduckgo.com") == "https://duckduckgo.com"
    assert router._extract_url_from_message("open http://localhost:3000/app") == "http://localhost:3000/app"
    assert router._extract_url_from_message("navigate to github.com/user/repo") == "https://github.com/user/repo"
    assert router._extract_url_from_message("open rhino") is None
    assert router._extract_url_from_message("hello there") is None

def test_classify_intent():
    router = IntelligenceRouter(
        default_provider=None,
        vector_store=None,
        mcp_manager=None,
        memory_manager=None
    )

    assert router.classify_intent("open nullpk.com") == UserIntent.DIRECT_ACTION
    assert router.classify_intent("open notepad") == UserIntent.DIRECT_ACTION
    assert router.classify_intent("open rhino") == UserIntent.COMPUTER_TASK
    assert router.classify_intent("hi") == UserIntent.CHAT
    assert router.classify_intent("fix the bug in main.py") == UserIntent.CODING_TASK

@pytest.mark.asyncio
async def test_process_message_open_url_direct_browser():
    from unittest.mock import AsyncMock, patch
    from nexus_ai.providers.base import LLMProvider

    mock_provider = AsyncMock(spec=LLMProvider)
    mock_provider.name = "nullpk"

    router = IntelligenceRouter(
        default_provider=mock_provider,
        vector_store=None,
        mcp_manager=None,
        memory_manager=None
    )

    with patch("nexus_ai.tools.builtin.browser_tools.execute_open_browser", new_callable=AsyncMock) as mock_open:
        mock_open.return_value = {
            "status": "success",
            "url": "https://nullpk.com",
            "message": "Opened browser session",
            "details": {"title": "Nullpk AI", "http_status": 200}
        }

        resp = await router.process_message("open nullpk.com")
        mock_open.assert_awaited_once_with({"url": "https://nullpk.com"}, workspace_root=None)
        assert "Nexus Browser Navigated" in resp.content
        assert "https://nullpk.com" in resp.content
        assert len(resp.tools_used) == 1
        assert resp.tools_used[0]["name"] == "open_browser"
