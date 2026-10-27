import json
from unittest.mock import AsyncMock
import pytest
from nexus_ai.forge.skill_compiler import SkillRegistry, SkillStatus
from nexus_ai.forge.skill_packages import parse_package, install_package, set_skill_enabled, active_instructions
from nexus_ai.forge.skill_executor import SkillExecutor, resolve_template


MARKDOWN = '---\nname: Check files\ndescription: Verify written files before claiming success.\n---\nRead back created files and compare their contents against the requested value.'


def workflow(tool='write_file'):
    return json.dumps({'format':'nexus-skill-v1','name':'Write a file','description':'Create a file in the selected workspace.',
        'inputs':{'path':{'name':'path','type':'string'},'content':{'name':'content','type':'string'}},
        'execution_steps':[{'action':'write','tool':tool,'template_parameters':{'path':'{{path}}','content':'{{content}}'}}]})


def test_markdown_preview_install_enable_and_reload(tmp_path):
    registry = SkillRegistry(str(tmp_path))
    skill,preview = parse_package(MARKDOWN,'SKILL.md',registry)
    assert registry.list_skills() == []
    installed = install_package(MARKDOWN,'SKILL.md',preview['sha256'],registry)
    assert installed.status == SkillStatus.DISABLED
    assert active_instructions(registry) == ''
    set_skill_enabled(installed.id,True,registry)
    reloaded = SkillRegistry(str(tmp_path))
    assert 'Read back created files' in active_instructions(reloaded)
    set_skill_enabled(installed.id,False,reloaded)
    assert active_instructions(reloaded) == ''


def test_workflow_tools_and_permissions_are_derived(tmp_path):
    registry = SkillRegistry(str(tmp_path))
    skill,preview = parse_package(workflow(),'file.json',registry)
    assert 'write_file' in skill.required_tools
    assert preview['missing_tools'] == []
    from nexus_ai.tools.registry import tool_registry
    assert skill.permissions == sorted(tool_registry.get_tool('write_file').required_permissions)


def test_missing_tools_prevent_enabling_but_allow_disabled_install(tmp_path):
    registry = SkillRegistry(str(tmp_path))
    content = workflow('unavailable_tool')
    _,preview = parse_package(content,'file.json',registry)
    installed = install_package(content,'file.json',preview['sha256'],registry)
    with pytest.raises(ValueError,match='unavailable'):
        set_skill_enabled(installed.id,True,registry)
    assert registry.get_skill(installed.id).status == SkillStatus.DISABLED


def test_duplicate_package_and_changed_preview_are_rejected(tmp_path):
    registry = SkillRegistry(str(tmp_path))
    _,preview = parse_package(MARKDOWN,'SKILL.md',registry)
    with pytest.raises(ValueError,match='changed'):
        install_package(MARKDOWN+'changed','SKILL.md',preview['sha256'],registry)
    install_package(MARKDOWN,'SKILL.md',preview['sha256'],registry)
    with pytest.raises(ValueError,match='already installed'):
        install_package(MARKDOWN,'SKILL.md',preview['sha256'],registry)


@pytest.mark.parametrize('content,filename', [('instructions','SKILL.md'),('{}','skill.json'),('data','archive.zip'),('x'*131073,'SKILL.md')], ids=['missing-metadata','wrong-format','unsupported-archive','oversized-file'])
def test_invalid_packages_are_rejected(tmp_path,content,filename):
    with pytest.raises(ValueError):
        parse_package(content,filename,SkillRegistry(str(tmp_path)))


def test_install_hooks_and_undeclared_inputs_are_rejected(tmp_path):
    registry = SkillRegistry(str(tmp_path))
    data = json.loads(workflow())
    data['install'] = 'run a command'
    with pytest.raises(ValueError,match='hooks'):
        parse_package(json.dumps(data),'skill.json',registry)
    data.pop('install')
    data['inputs'] = {}
    with pytest.raises(ValueError,match='Undeclared'):
        parse_package(json.dumps(data),'skill.json',registry)


@pytest.mark.asyncio
async def test_disabled_skill_does_not_execute_tools(tmp_path):
    registry = SkillRegistry(str(tmp_path))
    _,preview = parse_package(workflow(),'skill.json',registry)
    skill = install_package(workflow(),'skill.json',preview['sha256'],registry)
    executor = SkillExecutor(registry)
    executor.dispatcher.dispatch = AsyncMock()
    result = await executor.execute_skill(skill.id,{'path':'output.txt','content':'hello'},str(tmp_path))
    assert not result.success
    executor.dispatcher.dispatch.assert_not_awaited()


def test_templates_support_nested_values_without_executing_text():
    assert resolve_template({'values':['{{count}}','{{path}}/file.txt']},{'count':3,'path':'folder'}) == {'values':[3,'folder/file.txt']}


@pytest.mark.asyncio
async def test_installed_enabled_workflow_reads_real_workspace_file(tmp_path):
    workspace = tmp_path/'workspace'
    workspace.mkdir()
    (workspace/'input.txt').write_text('fixture input',encoding='utf-8')
    registry = SkillRegistry(str(tmp_path/'skills'))
    data = json.loads(workflow('read_file'))
    data['inputs'].pop('content')
    data['execution_steps'][0]['template_parameters'].pop('content')
    content = json.dumps(data)
    _,preview = parse_package(content,'read.json',registry)
    skill = install_package(content,'read.json',preview['sha256'],registry)
    set_skill_enabled(skill.id,True,registry)
    result = await SkillExecutor(registry).execute_skill(skill.id,{'path':'input.txt'},str(workspace))
    assert result.success and result.steps_executed == 1
    assert 'fixture input' in str(result.output)
    assert registry.get_skill(skill.id).usage_count == 1


@pytest.mark.asyncio
async def test_enabled_instruction_skill_reaches_agent_decision_prompt(tmp_path, monkeypatch):
    from nexus_ai.agent.executor import StepExecutor
    from nexus_ai.agent.models import Task, TaskStep
    from nexus_ai.providers.base import ChatResponse
    from types import SimpleNamespace
    registry = SkillRegistry(str(tmp_path/'skills'))
    _,preview = parse_package(MARKDOWN,'SKILL.md',registry)
    skill = install_package(MARKDOWN,'SKILL.md',preview['sha256'],registry)
    set_skill_enabled(skill.id,True,registry)
    import importlib
    monkeypatch.setattr(importlib.import_module('nexus_ai.forge.skill_compiler'), 'skill_registry', registry)
    chat = AsyncMock(return_value=ChatResponse(model='test',content='{"type":"BLOCKED","blocked_reason":"test"}'))
    task = Task(objective='Create a file')
    step = TaskStep(task_id=task.id,sequence_num=1,name='Create',description=task.objective)
    await StepExecutor(SimpleNamespace(chat=chat))._decide_next_action(step,task,[])
    assert any('Read back created files' in message.content for message in chat.call_args.args[0].messages)


def test_zip_package_with_skill_md_and_references(tmp_path):
    import io
    import base64
    import zipfile
    registry = SkillRegistry(str(tmp_path/'skills'))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('my-skill/SKILL.md', '---\nname: Python Reviewer\ndescription: Reviews Python code for PEP8 and safety.\ntools:\n  - read_file\n---\nAnalyze code diffs thoroughly.')
        zf.writestr('my-skill/references/pep8_guide.md', 'Always follow snake_case naming conventions.')
    b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    skill, preview = parse_package(b64, 'my-skill.zip', registry)
    assert skill.name == 'Python Reviewer'
    assert 'read_file' in skill.required_tools
    assert 'Analyze code diffs thoroughly.' in skill.instructions
    assert 'Supporting Reference: pep8_guide.md' in skill.instructions
    assert 'Always follow snake_case' in skill.instructions
    assert any('pep8_guide.md' in f for f in preview['files'])

    installed = install_package(b64, 'my-skill.zip', preview['sha256'], registry)
    assert installed.status == SkillStatus.DISABLED
    set_skill_enabled(installed.id, True, registry)
    assert 'Python Reviewer' in active_instructions(registry)


def test_zip_package_codex_markdown_header(tmp_path):
    import io
    import base64
    import zipfile
    registry = SkillRegistry(str(tmp_path/'skills'))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('SKILL.md', '# Performance Optimizer\n\nIdentifies and resolves execution bottlenecks in services.\n\nProfile database queries before touching index structures.')
    b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    skill, preview = parse_package(b64, 'optimizer.zip', registry)
    assert skill.name == 'Performance Optimizer'
    assert 'Identifies and resolves execution bottlenecks' in skill.description
    assert 'Profile database queries' in skill.instructions


def test_zip_package_with_json_workflow(tmp_path):
    import io
    import base64
    import zipfile
    registry = SkillRegistry(str(tmp_path/'skills'))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('workflow.json', workflow('write_file'))
    b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    skill, preview = parse_package(b64, 'workflow.zip', registry)
    assert 'write_file' in skill.required_tools
    assert skill.name == 'Write a file'


def test_zip_package_zip_slip_rejected(tmp_path):
    import io
    import base64
    import zipfile
    registry = SkillRegistry(str(tmp_path/'skills'))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('../../evil.txt', 'malicious payload')
        zf.writestr('SKILL.md', MARKDOWN)
    b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    with pytest.raises(ValueError, match='invalid or unsafe'):
        parse_package(b64, 'evil.zip', registry)

