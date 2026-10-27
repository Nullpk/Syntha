import json
from unittest.mock import AsyncMock

import pytest

from nexus_ai.agent.router import IntelligenceRouter, RoutingContext, UserIntent
from nexus_ai.providers.base import ChatResponse


@pytest.mark.asyncio
@pytest.mark.parametrize('message', ["whats your name", 'what should I call you?', 'How do you decide which tool to use?',
                                        'Explain what this URL means: https://www.example.com/user-name-form'])
async def test_conversation_cannot_launch_tools_even_in_agent_mode(message, monkeypatch):
    from nexus_ai.agent.runtime import agent_runtime
    import nexus_ai.tools.builtin.browser_tools as browser
    planner = AsyncMock(side_effect=AssertionError('Conversational turn entered task execution'))
    navigate = AsyncMock(side_effect=AssertionError('Conversation opened a browser'))
    search = AsyncMock(side_effect=AssertionError('Conversation searched the web'))
    monkeypatch.setattr(agent_runtime, 'execute_continuous_task', planner)
    monkeypatch.setattr(browser, 'execute_open_browser', navigate)
    monkeypatch.setattr(browser, 'execute_browser_search', search)
    provider = AsyncMock()
    provider.chat.side_effect = [
        ChatResponse(model='nullpk-3b', content=json.dumps({'intent': 'CHAT'})),
        # Even a hallucinated executable-looking answer cannot launch anything.
        ChatResponse(model='nullpk-3b', content='```python\nopen_browser("https://www.example.com/user-name-form")\n```')]
    router = IntelligenceRouter(provider, None, None, None)
    reply = await router.process_message(message, mode='AGENT', model='nullpk-3b')
    assert reply.task_id is None
    planner.assert_not_awaited()
    navigate.assert_not_awaited()
    search.assert_not_awaited()
    assert provider.chat.await_count == 2
    answer_prompt = provider.chat.call_args.args[0].messages[0].content
    assert 'No tools are available' in answer_prompt


@pytest.mark.asyncio
async def test_semantic_decision_comes_from_model_not_keyword_rules():
    provider = AsyncMock()
    provider.chat.side_effect = [ChatResponse(model='nullpk-3b', content='{"intent":"ACTION"}'),
                                 ChatResponse(model='nullpk-3b', content='{"intent":"CODING_TASK"}')]
    router = IntelligenceRouter(provider, None, None, None)
    ctx = RoutingContext(provider, mode='AGENT')
    assert await router.infer_intent(ctx, 'Please implement what we discussed', 'nullpk-3b') == UserIntent.CODING_TASK
    request = provider.chat.call_args.args[0]
    assert request.model == 'nullpk-3b'
    assert request.metadata['response_format']['schema']['properties']['intent']['enum']


@pytest.mark.asyncio
async def test_invalid_routing_output_never_authorizes_tools():
    provider = AsyncMock()
    provider.chat.return_value = ChatResponse(model='nullpk-3b', content='open a website')
    router = IntelligenceRouter(provider, None, None, None)
    assert await router.infer_intent(RoutingContext(provider, mode='AGENT'), 'a question') == UserIntent.CHAT


@pytest.mark.asyncio
@pytest.mark.parametrize('skill_msg', ['Use skill: autoyt', 'Use skill: autoyt - ', '[skill: autoyt]', 'select skill autoyt'])
async def test_skill_activation_returns_active_card_without_launching_tasks(skill_msg, monkeypatch):
    from nexus_ai.forge.skill_compiler import skill_registry, CompiledSkill
    fake_skill = CompiledSkill(
        id='skill_e8b002fef1e3',
        name='autoyt',
        description='Beyond the Quote Shorts workflow',
        instructions='Instructions for autoyt'
    )
    monkeypatch.setattr(skill_registry, 'list_skills', lambda: [fake_skill])
    provider = AsyncMock()
    router = IntelligenceRouter(provider, None, None, None)
    reply = await router.process_message(skill_msg, mode='AGENT', model='nullpk-3b')
    assert 'Skill Active: **autoyt**' in reply.content
    assert reply.task_id is None
    provider.chat.assert_not_awaited()

