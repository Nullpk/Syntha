import pytest
from nexus_ai.providers.base import ChatResponse
from nexus_ai.agent.router import IntelligenceRouter, RoutingContext, UserIntent

def test_extract_url_from_message():
    router = IntelligenceRouter(
        default_provider=None,
        vector_store=None,
        mcp_manager=None,
        memory_manager=None
    )

    assert router._extract_url_from_message("open nullpk.com") == "https://nullpk.com"
    assert router._extract_url_from_message("open zsdecor.pk") == "https://zsdecor.pk"
    assert router._extract_url_from_message("open google") == "https://google.com"
    assert router._extract_url_from_message("open google in nexus") == "https://google.com"
    assert router._extract_url_from_message("open google.com in nexus") == "https://google.com"
    assert router._extract_url_from_message("open maxon.net") == "https://maxon.net"
    assert router._extract_url_from_message("browse https://duckduckgo.com") == "https://duckduckgo.com"
    assert router._extract_url_from_message("open http://localhost:3000/app") == "http://localhost:3000/app"
    assert router._extract_url_from_message("navigate to github.com/user/repo") == "https://github.com/user/repo"
    assert router._extract_url_from_message("open rhino") is None
    assert router._extract_url_from_message("hello there") is None

@pytest.mark.asyncio
async def test_chat_mode_keeps_tools_unavailable():
    router = IntelligenceRouter(
        default_provider=None,
        vector_store=None,
        mcp_manager=None,
        memory_manager=None
    )

    assert await router.infer_intent(RoutingContext(None, mode="CHAT"), "Explain browser tools") == UserIntent.CHAT

@pytest.mark.asyncio
async def test_process_message_open_url_direct_browser():
    from unittest.mock import AsyncMock, patch
    from nexus_ai.providers.base import LLMProvider

    mock_provider = AsyncMock(spec=LLMProvider)
    mock_provider.name = "nullpk"
    mock_provider.chat.side_effect = [ChatResponse(model="nullpk-3b", content='{"intent":"ACTION"}'), ChatResponse(model="nullpk-3b", content='{"intent":"DIRECT_ACTION"}'), ChatResponse(model='nullpk-3b', content='{"missing_details":[]}')]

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
        assert "Syntha Browser Navigated" in resp.content
        assert "https://nullpk.com" in resp.content
        assert len(resp.tools_used) == 1
        assert resp.tools_used[0]["name"] == "open_browser"

def test_extract_search_query():
    router = IntelligenceRouter(
        default_provider=None,
        vector_store=None,
        mcp_manager=None,
        memory_manager=None
    )

    assert router._extract_search_query("search nullpk here") == ("nullpk", "CURRENT_PAGE")
    assert router._extract_search_query("search cinema 4d on nullpk.com") == ("cinema 4d", "https://nullpk.com")
    assert router._extract_search_query("search cinema 4d on nullpk") == ("cinema 4d", "https://nullpk.com")
    assert router._extract_search_query("search for cinema 4d on google") == ("cinema 4d", "https://google.com")
    assert router._extract_search_query("search cinema 4d") == ("cinema 4d", None)
    assert router._extract_search_query("google nullpk") == ("nullpk", None)
    assert router._extract_search_query("find blender tutorials on the web") == ("blender tutorials", "https://google.com")
    assert router._extract_search_query("what is search algorithm") is None
    assert router._extract_search_query("fix the bug in search") is None

@pytest.mark.asyncio
async def test_process_message_search_direct_browser():
    from unittest.mock import AsyncMock, patch
    from nexus_ai.providers.base import LLMProvider

    mock_provider = AsyncMock(spec=LLMProvider)
    mock_provider.name = "nullpk"
    mock_provider.chat.side_effect = [ChatResponse(model="nullpk-3b", content='{"intent":"ACTION"}'), ChatResponse(model="nullpk-3b", content='{"intent":"DIRECT_ACTION"}'), ChatResponse(model='nullpk-3b', content='{"missing_details":[]}')]

    router = IntelligenceRouter(
        default_provider=mock_provider,
        vector_store=None,
        mcp_manager=None,
        memory_manager=None
    )

    with patch("nexus_ai.tools.builtin.browser_tools.execute_browser_search", new_callable=AsyncMock) as mock_search:
        mock_search.return_value = {
            "status": "success",
            "query": "nullpk",
            "url": "https://nullpk.com",
            "title": "NullPK - Software, Freebies, Premium Digital Products",
            "visual_coordinates": {"x": 625, "y": 35},
            "results": [
                {
                    "title": "Cinema 4D Models - NullPK",
                    "href": "https://nullpk.com/c4d-models",
                    "snippet": "High quality assets and 3D models."
                }
            ]
        }

        resp = await router.process_message("search nullpk here")
        mock_search.assert_awaited_once_with({"query": "nullpk", "target_site": "CURRENT_PAGE", "prefer_current_page": True}, workspace_root=None)
        assert "Autonomous Browser Search" in resp.content
        assert "nullpk" in resp.content
        assert "Vision detected search field" in resp.content
        assert "Cinema 4D Models - NullPK" in resp.content
        assert len(resp.tools_used) == 1
        assert resp.tools_used[0]["name"] == "browser_search"

@pytest.mark.asyncio
async def test_process_message_search_on_nullpk_com():
    from unittest.mock import AsyncMock, patch
    from nexus_ai.providers.base import LLMProvider

    mock_provider = AsyncMock(spec=LLMProvider)
    mock_provider.name = "nullpk"
    mock_provider.chat.side_effect = [ChatResponse(model="nullpk-3b", content='{"intent":"ACTION"}'), ChatResponse(model="nullpk-3b", content='{"intent":"DIRECT_ACTION"}'), ChatResponse(model='nullpk-3b', content='{"missing_details":[]}')]

    router = IntelligenceRouter(
        default_provider=mock_provider,
        vector_store=None,
        mcp_manager=None,
        memory_manager=None
    )

    with patch("nexus_ai.tools.builtin.web_search.execute_web_search", new_callable=AsyncMock) as mock_search:
        mock_search.return_value = {
            "status": "success",
            "query": "cinema 4d",
            "url": "https://nullpk.com/search?q=cinema%204d",
            "title": "Search | NullPK",
            "visual_coordinates": {"x": 625, "y": 35},
            "results": [
                {
                    "title": "Cinema 4d modeling tutorial beginner",
                    "href": "https://nullpk.com/cinema-4d-modeling-tutorial-beginner",
                    "snippet": "Mastering 3D modeling in cinema 4d."
                }
            ]
        }

        resp = await router.process_message("search cinema 4d on nullpk.com")
        mock_search.assert_awaited_once_with({"query": "cinema 4d site:nullpk.com"}, workspace_root=None)
        assert "Web search" in resp.content
        assert "Mastering 3D modeling" in resp.content
        assert "https://nullpk.com" in resp.content
        assert "Cinema 4d modeling tutorial beginner" in resp.content
        assert len(resp.tools_used) == 1
        assert resp.tools_used[0]["name"] == "web_search"


