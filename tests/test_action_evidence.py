import pytest
from jsonschema import validate, ValidationError
from nexus_ai.agent.models import Task, TaskStep, TaskStatus, ApprovalRequest
from nexus_ai.agent.executor import StepExecutor, decision_response_format
from nexus_ai.agent.verifier import OutcomeVerifier
from nexus_ai.agent.orchestrator import AgentOrchestrator
from nexus_ai.agent.checkpoints import CheckpointManager
from nexus_ai.tools.schemas import ToolInvocation, ToolResult
from test_execution_recovery import Script, call


def test_empty_checks_cannot_verify_an_unexecuted_action():
    step = TaskStep(task_id='t', sequence_num=1, name='Open application', description='Open application')
    checks = OutcomeVerifier().verify_step(step)
    assert checks and not all(check.passed for check in checks)
    assert 'No tool execution evidence' in checks[0].evidence


def test_reported_prose_is_never_a_completion_decision():
    step = TaskStep(task_id='t', sequence_num=1, name='Open application', description='Open application')
    decision = StepExecutor(Script([]))._parse_decision_json('Action: use open_app\nArguments: {"app_name": "Rhino"}', step)
    assert decision.type.value == 'CONTINUE'


def test_decision_schema_rejects_prose_unknown_tools_and_empty_calls():
    schema = decision_response_format(['discover_tools'])['schema']
    validate(call('discover_tools', {'names': ['connected_tool']}), schema)
    for value in ['Action: open_app', call('invented', {}), {'type': 'TOOL_CALL', 'tool_calls': []}]:
        with pytest.raises(ValidationError):
            validate(value, schema)


@pytest.mark.asyncio
async def test_premature_completion_gets_feedback_then_actual_execution(tmp_path):
    (tmp_path / 'evidence.txt').write_text('observable result')
    provider = Script([{'type': 'FINAL_ANSWER', 'proposed_result': 'Done'},
                       call('read_file', {'path': 'evidence.txt'}),
                       {'type': 'FINAL_ANSWER', 'proposed_result': 'Observed result'}])
    task = Task(objective='Inspect evidence.txt', workspace_root=str(tmp_path))
    step = TaskStep(task_id=task.id, sequence_num=1, name='Inspect', description='Inspect actual contents')
    result = await StepExecutor(provider).execute_step(step, task)
    assert result.status.value == 'COMPLETED'
    assert len(provider.requests) == 3
    assert 'No tool execution evidence' in provider.requests[1].messages[0].content
    assert result.tool_results[0].success
    assert result.tool_results[0].output['content'] == 'observable result'


@pytest.mark.asyncio
async def test_setup_plan_retains_original_goal(tmp_path):
    provider = Script([[{'step_name': 'Open application', 'description': 'Launch connected application', 'verification_rules': []}]])
    runtime = AgentOrchestrator(provider, CheckpointManager(str(tmp_path / 'tasks.db')))
    task = await runtime.create_task('Make requested geometry')
    planned = await runtime.plan_task(task.id)
    assert len(planned.steps) == 2
    assert task.objective in planned.steps[-1].description
    assert planned.steps[-1].success_criteria == task.objective


@pytest.mark.asyncio
async def test_approved_call_resumes_same_step_with_observation(tmp_path, monkeypatch):
    runtime = AgentOrchestrator(Script([]), CheckpointManager(str(tmp_path / 'tasks.db')))
    task = await runtime.create_task('Perform and inspect application work')
    step = TaskStep(task_id=task.id, sequence_num=1, name='Work', description='Do work then inspect')
    invocation = ToolInvocation(tool_name='application_action', arguments={'value': 1}, task_id=task.id, step_id=step.id)
    approval = ApprovalRequest(task_id=task.id, step_id=step.id, tool_invocation=invocation,
                               permission_tier='SENSITIVE', description='Authorize one call')
    task.steps = [step]
    task.pending_approvals = [approval]
    task.status = TaskStatus.WAITING_FOR_APPROVAL
    runtime.checkpoints.save_task(task)
    async def dispatch(**kwargs):
        assert kwargs['is_pre_approved']
        return ToolResult(invocation_id=invocation.id, tool_name=invocation.tool_name, success=True, output={'object_id': '123'})
    async def resume(task_id):
        saved = runtime.checkpoints.get_task(task_id)
        assert saved.current_step_index == 0
        assert saved.steps[0].status.value == 'PENDING'
        assert saved.observations[-1].output == {'object_id': '123'}
        assert saved.steps[0].tool_invocations[0].id == invocation.id
        return saved
    monkeypatch.setattr('nexus_ai.agent.orchestrator.tool_dispatcher.dispatch', dispatch)
    monkeypatch.setattr(runtime, 'run_task', resume)
    await runtime.approve_and_resume(task.id, approval.id, True)


def test_native_decoding_disallows_completion_before_evidence():
    schema = decision_response_format(['discover_tools'], allow_completion=False)['schema']
    with pytest.raises(ValidationError):
        validate({'type': 'FINAL_ANSWER', 'proposed_result': 'Done without evidence'}, schema)
    validate(call('discover_tools', {'names': ['connected_tool']}), schema)


@pytest.mark.asyncio
async def test_repeated_empty_completion_claims_escalate_instead_of_spinning():
    from nexus_ai.agent.models import Task
    provider = Script([{'type': 'FINAL_ANSWER', 'proposed_result': 'Done'}] * 5)
    task = Task(objective='Perform actual work')
    step = TaskStep(task_id=task.id, sequence_num=1, name='Work', description='Perform actual work')
    result = await StepExecutor(provider).execute_step(step, task)
    assert result.status.value == 'FAILED'
    assert 'without new execution progress' in result.error
    assert len(provider.requests) == task.budget.max_repeated_actions
