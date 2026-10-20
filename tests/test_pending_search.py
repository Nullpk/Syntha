import json
import sqlite3
from unittest.mock import AsyncMock

import pytest
from nexus_ai.agent.pending_search import PendingSearchStore
from nexus_ai.agent.router import IntelligenceRouter
from nexus_ai.providers.base import ChatResponse


def test_store_survives_restart_and_isolates_conversations_and_workspace(tmp_path):
    path = tmp_path / 'pending.db'
    store = PendingSearchStore(path)
    messages = [{'role':'user','content':'Find flights'}]
    store.save('a', str(tmp_path), messages)
    restarted = PendingSearchStore(path)
    assert restarted.get('a', str(tmp_path))['messages'] == messages
    assert restarted.get('b', str(tmp_path)) is None
    assert restarted.get('a', str(tmp_path/'other')) is None
    assert restarted.get('a', str(tmp_path)) is None
    store.save('default', None, messages)
    assert store.get('default', None) is None


def test_expired_request_is_removed(tmp_path):
    store = PendingSearchStore(tmp_path/'pending.db')
    store.save('a',None,[{'role':'user','content':'Find flights'}])
    with sqlite3.connect(store.path) as conn:
        conn.execute('UPDATE pending_search SET updated=0')
    assert store.get('a',None) is None


def make_router(path, relation='CONTINUE'):
    provider = AsyncMock()
    provider.chat.return_value = ChatResponse(model='local', content=json.dumps({'relation':relation}))
    store = PendingSearchStore(path)
    router = IntelligenceRouter(provider,None,None,None,pending_search_store=store)
    return router,store


@pytest.mark.asyncio
async def test_saved_clarification_resumes_after_router_restart_without_client_history(tmp_path):
    path = tmp_path/'pending.db'
    router,store = make_router(path)
    router._process_message = AsyncMock(return_value=ChatResponse(model='local',content='Which date?',needs_clarification=True))
    await router.process_message('Find flights Lahore to Dubai',session_id='a')
    restarted,store = make_router(path)
    restarted._process_message = AsyncMock(return_value=ChatResponse(model='local',content='Results',tools_used=[{'name':'web_search','success':True}]))
    await restarted.process_message('November 12 2026',session_id='a')
    history = restarted._process_message.call_args.args[1]
    assert history[0]['content'] == 'Find flights Lahore to Dubai'
    assert history[1]['content'] == 'Which date?'
    assert store.get('a',None) is None


@pytest.mark.asyncio
@pytest.mark.parametrize('relation', ['CANCEL','NEW'])
async def test_abandoning_pending_work_clears_it(tmp_path,relation):
    router,store = make_router(tmp_path/'pending.db',relation)
    store.save('a',None,[{'role':'user','content':'Find flights'}])
    router._process_message = AsyncMock(return_value=ChatResponse(model='local',content='Hello'))
    await router.process_message('cancel it' if relation=='CANCEL' else 'What is a compiler?',session_id='a')
    assert store.get('a',None) is None
    if relation == 'CANCEL':
        router._process_message.assert_not_awaited()
    else:
        assert router._process_message.call_args.args[1] == []


@pytest.mark.asyncio
async def test_failed_search_is_retained_for_retry(tmp_path):
    router,store = make_router(tmp_path/'pending.db')
    router._process_message = AsyncMock(return_value=ChatResponse(model='local',content='Add search key',tools_used=[{'name':'web_search','success':False}]))
    await router.process_message('search documentation',session_id='a')
    assert store.get('a',None)['messages'][0]['content'] == 'search documentation'


@pytest.mark.asyncio
async def test_invalid_relation_does_not_execute_or_discard_pending_request(tmp_path):
    router,store = make_router(tmp_path/'pending.db')
    router.default_provider.chat.return_value = ChatResponse(model='local',content='not JSON')
    store.save('a',None,[{'role':'user','content':'Find flights'}])
    router._process_message = AsyncMock()
    await router.process_message('tomorrow',session_id='a')
    router._process_message.assert_not_awaited()
    assert store.get('a',None) is not None


@pytest.mark.asyncio
async def test_chat_mode_does_not_resume_pending_tools(tmp_path):
    router,store = make_router(tmp_path/'pending.db')
    store.save('a',None,[{'role':'user','content':'Find flights'}])
    router._process_message = AsyncMock(return_value=ChatResponse(model='local',content='Explanation'))
    await router.process_message('Explain flights',session_id='a',mode='CHAT')
    router.default_provider.chat.assert_not_awaited()
    assert store.get('a',None) is not None
