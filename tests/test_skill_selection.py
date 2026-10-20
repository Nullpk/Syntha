import json
import importlib
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from nexus_ai.agent.models import Task,TaskStep
from nexus_ai.agent.executor import StepExecutor
from nexus_ai.forge.skill_compiler import CompiledSkill, SkillRegistry, SkillStatus
from nexus_ai.forge.skill_selection import select_workflow, available_workflows
from nexus_ai.providers.base import ChatResponse


def registry_with_workflow(tmp_path):
    registry = SkillRegistry(str(tmp_path))
    registry.save_skill(CompiledSkill(id='read_recipe',name='Read a file',description='Inspect the contents of a requested file.',
        required_tools=['read_file'],execution_steps=[{'action':'read','tool':'read_file','template_parameters':{'path':'{{path}}'}}]))
    return registry


@pytest.mark.asyncio
async def test_selection_is_once_per_task_and_disabled_skill_is_not_reused(tmp_path):
    registry = registry_with_workflow(tmp_path)
    provider = SimpleNamespace(chat=AsyncMock(return_value=ChatResponse(model='local',content='{"reason":"Matches file inspection","skill_id":"read_recipe"}')))
    task = Task(objective='Read input.txt')
    assert (await select_workflow(provider,task,registry)).id == 'read_recipe'
    assert (await select_workflow(provider,task,registry)).id == 'read_recipe'
    assert provider.chat.await_count == 1
    registry.save_skill(registry.get_skill('read_recipe').model_copy(update={'status':SkillStatus.DISABLED}))
    assert await select_workflow(provider,task,registry) is None


@pytest.mark.asyncio
@pytest.mark.parametrize('response', ['{"reason":"Unrelated","skill_id":"NONE"}', 'not json', '{"skill_id":"uninstalled"}'])
async def test_invalid_or_no_match_does_not_choose_a_workflow(tmp_path,response):
    registry = registry_with_workflow(tmp_path)
    provider = SimpleNamespace(chat=AsyncMock(return_value=ChatResponse(model='local',content=response)))
    task = Task(objective='Create a drawing')
    assert await select_workflow(provider,task,registry) is None
    assert task.selected_skill_id is None


def test_unavailable_tools_are_not_selectable(tmp_path):
    registry = registry_with_workflow(tmp_path)
    registry.save_skill(registry.get_skill('read_recipe').model_copy(update={'required_tools':['missing_tool']}))
    assert available_workflows(registry) == []


@pytest.mark.asyncio
async def test_recipe_changes_do_not_silently_replace_checkpointed_selection(tmp_path):
    registry = registry_with_workflow(tmp_path)
    provider = SimpleNamespace(chat=AsyncMock(return_value=ChatResponse(model='local',content='{"reason":"Matches","skill_id":"read_recipe"}')))
    task = Task(objective='Read input.txt')
    await select_workflow(provider,task,registry)
    assert task.selected_skill_sha256
    registry.save_skill(registry.get_skill('read_recipe').model_copy(update={'description':'Different recipe'}))
    assert await select_workflow(provider,task,registry) is None


@pytest.mark.asyncio
async def test_recipe_reaches_normal_decision_prompt_without_executing_it(tmp_path,monkeypatch):
    registry = registry_with_workflow(tmp_path)
    monkeypatch.setattr(importlib.import_module('nexus_ai.forge.skill_compiler'),'skill_registry',registry)
    chat = AsyncMock(side_effect=[ChatResponse(model='local',content='{"reason":"File inspection","skill_id":"read_recipe"}'),
                                ChatResponse(model='local',content='{"type":"BLOCKED","blocked_reason":"test"}')])
    task = Task(objective='Read input.txt')
    step = TaskStep(task_id=task.id,sequence_num=1,name='Read',description=task.objective)
    decision = await StepExecutor(SimpleNamespace(chat=chat))._decide_next_action(step,task,[])
    assert decision.type.value == 'BLOCKED'
    prompt = '\n'.join(m.content for m in chat.call_args.args[0].messages)
    assert 'SELECTED WORKFLOW RECIPE' in prompt and 'Read a file' in prompt
    assert 'does not authorize tools' in prompt
    assert task.selected_skill_id == 'read_recipe'
