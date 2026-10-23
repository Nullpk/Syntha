import pytest
from nexus_ai.agent.planner import TaskPlanner
from nexus_ai.tools.builtin.file_tools import execute_write_file
from test_execution_recovery import Script


@pytest.mark.asyncio
@pytest.mark.parametrize('contents', ['first\nsecond\n', 'first\r\nsecond\r\n'])
async def test_file_tool_preserves_explicit_line_endings(tmp_path, contents):
    await execute_write_file({'path':'result.txt', 'content':contents}, str(tmp_path))
    assert (tmp_path/'result.txt').read_bytes() == contents.encode('utf-8')


@pytest.mark.asyncio
async def test_invalid_rule_gets_one_model_repair():
    malformed = [{'step_name':'Write file','description':'Create requested output',
                  'verification_rules':[{'rule_name':'check contents'}]}]
    valid = [{'step_name':'Write file','description':'Create requested output',
              'verification_rules':[{'rule_type':'file_content_equals','parameters':{'path':'note.md','content':'literal'}}]}]
    provider = Script([malformed, valid])
    plan = await TaskPlanner(provider).create_plan('Write note.md containing literal')
    assert plan[0]['verification_rules'] == valid[0]['verification_rules']
    assert len(provider.requests) == 2
    assert 'schema validation' in provider.requests[1].messages[-1].content
    assert provider.requests[1].messages[1].content == 'Write note.md containing literal'


@pytest.mark.asyncio
async def test_repeated_bad_rule_fails_without_silent_acceptance():
    bad = [{'description':'Write requested output','verification_rules':[{'rule_type':'invented_check'}]}]
    provider = Script([bad, bad])
    with pytest.raises(ValueError, match='after one repair'):
        await TaskPlanner(provider).create_plan('Write requested output')
    assert len(provider.requests) == 2


@pytest.mark.asyncio
async def test_application_plan_uses_constrained_output_without_fake_window_check():
    from jsonschema import validate, ValidationError
    from nexus_ai.agent.models import Task
    plan = [{'step_name': 'Inspect application', 'description': 'Discover MCP schemas and inspect units.',
             'required_tools': ['discover_tools'], 'expected_artifacts': [],
             'success_criteria': 'Document units and existing objects observed through MCP.',
             'risk_level': 'LOW', 'verification_rules': []}]
    provider = Script([plan, plan])
    planner = TaskPlanner(provider)
    assert await planner.create_plan('make shoe in rhino', 'web_search: Search the web\nmcp_rhino_get_context: Inspect the connected Rhino document') == plan
    prompt = provider.requests[0].messages[0].content
    assert prompt.index('mcp_rhino_get_context:') < prompt.index('web_search:')
    await planner.replan(Task(objective='make shoe in rhino'), 'Need dimensions')
    for request in provider.requests:
        schema = request.metadata['response_format']['schema']
        validate(plan, schema)
        bad = [dict(plan[0], verification_rules=[{'rule_type': 'window_open', 'parameters': {'path': 'Rhino'}}])]
        with pytest.raises(ValidationError):
            validate(bad, schema)
        assert 'observable results' in request.messages[0].content


@pytest.mark.asyncio
@pytest.mark.parametrize('bad', [[], [7], [{'description': 'Inspect', 'verification_rules': [{'rule_type': 'file_contains', 'parameters': {'path': 'a.txt'}}]}]])
async def test_malformed_plans_and_incomplete_checks_are_repaired(bad):
    valid = [{'description': 'Inspect real tool results', 'verification_rules': []}]
    provider = Script([bad, valid])
    assert await TaskPlanner(provider).create_plan('make shoe in rhino') == valid
    assert len(provider.requests) == 2


@pytest.mark.asyncio
async def test_application_success_criteria_survive_checkpoint_and_reach_executor(tmp_path):
    from nexus_ai.agent.checkpoints import CheckpointManager
    from nexus_ai.agent.orchestrator import AgentOrchestrator
    provider = Script([[{'step_name': 'Inspect geometry', 'description': 'Inspect objects through connected tools.',
        'success_criteria': 'New shoe object exists with specified dimensions.', 'verification_rules': []}],
        {'type': 'FINAL_ANSWER', 'proposed_result': 'inspection result'}])
    checkpoints = CheckpointManager(db_path=str(tmp_path / 'tasks.db'))
    runtime = AgentOrchestrator(provider, checkpoints)
    task = await runtime.create_task('make shoe in rhino')
    task = await runtime.plan_task(task.id)
    saved = checkpoints.get_task(task.id)
    assert saved.steps[0].success_criteria == 'New shoe object exists with specified dimensions.'
    await runtime.executor._decide_next_action(saved.steps[0], saved, [])
    assert saved.steps[0].success_criteria in provider.requests[-1].messages[0].content
