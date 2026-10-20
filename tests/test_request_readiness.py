from unittest.mock import AsyncMock, patch
import pytest
from nexus_ai.agent.router import IntelligenceRouter
from nexus_ai.providers.base import ChatResponse, LLMProvider
from nexus_ai.browser.browser_session import search_page_blocked


@pytest.mark.asyncio
async def test_incomplete_request_asks_model_question_without_tools():
    provider = AsyncMock(spec=LLMProvider)
    provider.chat.side_effect = [
        ChatResponse(model='nullpk-3b', content='{"intent":"ACTION"}'),
        ChatResponse(model='nullpk-3b', content='{"intent":"DIRECT_ACTION"}'),
        ChatResponse(model='nullpk-3b', content='{"missing_details":["route","dates"]}'), ChatResponse(model='nullpk-3b', content='{"value":""}'), ChatResponse(model='nullpk-3b', content='{"value":""}')]
    router = IntelligenceRouter(provider, None, None, None)
    with patch('nexus_ai.tools.builtin.browser_tools.execute_browser_search', new_callable=AsyncMock) as search:
        reply = await router.process_message('find me cheapest filight', mode='AGENT')
    search.assert_not_awaited()
    assert reply.content == 'Could you provide route, dates?'
    assert not reply.tools_used and not reply.task_id


@pytest.mark.asyncio
async def test_readiness_includes_user_history():
    provider = AsyncMock(spec=LLMProvider)
    provider.chat.return_value = ChatResponse(model='nullpk-3b', content='{"intent":"CHAT"}')
    router = IntelligenceRouter(provider, None, None, None)
    await router.process_message('next Friday', session_history=[{'role':'user','content':'Lahore to Dubai'}])
    prompt = provider.chat.call_args_list[0].args[0].messages
    assert any('Lahore to Dubai' in m.content for m in prompt)


@pytest.mark.parametrize('url,title,text,expected', [
    ('https://www.google.com/sorry/index?continue=search', 'Google', 'Terms of service', True),
    ('https://search.example/search', 'Human verification', 'Verify you are human', True),
    ('https://www.google.com/search?q=test', 'Results', 'Our systems have detected unusual traffic', True),
    ('https://www.google.com/search?q=test', 'Results', 'Flight comparison results', False),
    ('https://notgoogle.com/sorry', 'Article', 'Ordinary article', False),
])
def test_blocked_search_pages(url, title, text, expected):
    assert search_page_blocked(url, title, text) is expected


@pytest.mark.asyncio
async def test_blocked_search_does_not_claim_success_or_capture_training():
    provider = AsyncMock(spec=LLMProvider)
    provider.name = 'Nullpk'
    provider.chat.side_effect = [ChatResponse(model='nullpk-3b', content='{"intent":"ACTION"}'),
                                ChatResponse(model='nullpk-3b', content='{"intent":"DIRECT_ACTION"}'), ChatResponse(model='nullpk-3b', content='{"missing_details":[]}')]
    router = IntelligenceRouter(provider, None, None, None)
    with patch('nexus_ai.tools.builtin.web_search.execute_web_search', new_callable=AsyncMock) as search, patch('nexus_ai.forge.distillation.forge.capture_trajectory') as capture:
        search.return_value = {'status':'blocked', 'error':'Search provider blocked automated access.', 'results':[{'title':'Terms','href':'https://example.com'}]}
        reply = await router.process_message('search Python documentation')
    assert 'blocked' in reply.content
    assert 'Top Search Results' not in reply.content
    assert reply.tools_used[0]['success'] is False
    capture.assert_not_called()


@pytest.mark.asyncio
async def test_clarification_answers_reach_search_with_prior_route():
    provider = AsyncMock(spec=LLMProvider)
    provider.name = 'Nullpk'
    provider.chat.side_effect = [
        ChatResponse(model='local', content='{"requested_result":"Find cheapest one-way flights Lahore to Dubai November 12 2026","intent":"ACTION"}'),
        ChatResponse(model='local', content='{"intent":"DIRECT_ACTION"}'),
        ChatResponse(model='local', content='{"missing_details":[]}')]
    history = [{'role':'user','content':'Find cheapest flights'},
               {'role':'assistant','content':'Which route?'},
               {'role':'user','content':'Lahore to Dubai'},
               {'role':'assistant','content':'What date?'}]
    router = IntelligenceRouter(provider,None,None,None)
    with patch('nexus_ai.tools.builtin.web_search.execute_web_search', new_callable=AsyncMock) as search:
        search.return_value = {'status':'success','results':[]}
        reply = await router.process_message('November 12 2026, one way', session_history=history)
    query = search.call_args.args[0]['query']
    assert all(value in query for value in ('Lahore','Dubai','November 12 2026'))
    assert reply.tools_used[0]['name'] == 'web_search'


@pytest.mark.asyncio
async def test_false_missing_date_is_reviewed_using_literal_user_evidence():
    provider = AsyncMock(spec=LLMProvider)
    provider.name = 'Nullpk'
    provider.chat.side_effect = [
        ChatResponse(model='local',content='{"intent":"ACTION","requested_result":"Find flights"}'),
        ChatResponse(model='local',content='{"intent":"DIRECT_ACTION"}'),
        ChatResponse(model='local',content='{"missing_details":["departure date"]}'),
        ChatResponse(model='local',content='{"value":"November 12 2026"}')]
    router = IntelligenceRouter(provider,None,None,None)
    with patch('nexus_ai.tools.builtin.web_search.execute_web_search',new_callable=AsyncMock) as search:
        search.return_value = {'status':'success','results':[]}
        await router.process_message('Find flights Lahore to Dubai November 12 2026, one way')
    search.assert_awaited_once()

