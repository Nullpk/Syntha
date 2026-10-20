import httpx
import pytest
from unittest.mock import AsyncMock, patch
from nexus_ai.tools.builtin.web_search import search_web
from nexus_ai.agent.router import IntelligenceRouter
from nexus_ai.providers.base import ChatResponse, LLMProvider


@pytest.mark.asyncio
async def test_structured_search_uses_api_and_normalizes_sources():
    def handler(request):
        assert request.url.host == 'api.search.brave.com'
        assert request.headers['X-Subscription-Token'] == 'test-secret'
        assert request.url.params['q'] == 'Python documentation'
        return httpx.Response(200, json={'web':{'results':[
            {'title':'<b>Python</b>', 'url':'https://docs.python.org/', 'description':'Official &amp; current'},
            {'title':'Unsafe link','url':'javascript:alert(1)'}]}})
    result = await search_web('Python documentation', 'test-secret', httpx.MockTransport(handler))
    assert result['results'] == [{'title':'Python','href':'https://docs.python.org/','snippet':'Official & current'}]
    assert result['browser_used'] is False
    assert 'test-secret' not in str(result)


@pytest.mark.asyncio
@pytest.mark.parametrize('status', [401,403,429,500])
async def test_api_errors_do_not_leak_secrets(status):
    transport = httpx.MockTransport(lambda r:httpx.Response(status, text='secret provider diagnostics'))
    result = await search_web('query', 'test-secret', transport)
    assert result['status'] == 'error' and result['results'] == []
    assert 'secret' not in str(result)


@pytest.mark.asyncio
async def test_missing_key_never_makes_a_request():
    def forbidden(request):
        raise AssertionError('Network must not run')
    result = await search_web('query', None, httpx.MockTransport(forbidden))
    assert result['error_code'] == 'SEARCH_NOT_CONFIGURED'


@pytest.mark.asyncio
async def test_router_uses_web_tool_without_browser_or_training():
    provider = AsyncMock(spec=LLMProvider)
    provider.name = 'Nullpk'
    provider.chat.side_effect = [ChatResponse(model='local', content='{"intent":"ACTION"}'),
                                ChatResponse(model='local', content='{"intent":"DIRECT_ACTION"}'),
                                ChatResponse(model='local', content='{"missing_details":[]}')]
    router = IntelligenceRouter(provider,None,None,None)
    with patch('nexus_ai.tools.builtin.web_search.execute_web_search',new_callable=AsyncMock) as search, patch('nexus_ai.tools.builtin.browser_tools.execute_browser_search',new_callable=AsyncMock) as browser, patch('nexus_ai.forge.distillation.forge.capture_trajectory') as capture:
        search.return_value = {'status':'success','results':[{'title':'Python','href':'https://docs.python.org','snippet':'Official docs'}]}
        reply = await router.process_message('search Python documentation')
    browser.assert_not_awaited()
    capture.assert_not_called()
    assert reply.tools_used[0]['name'] == 'web_search'
    assert '[Python](https://docs.python.org)' in reply.content


def test_web_search_is_available_in_agent_registry():
    from nexus_ai.tools.registry import tool_registry
    assert tool_registry.get_tool('web_search') is not None
