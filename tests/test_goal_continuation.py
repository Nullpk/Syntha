import asyncio
from unittest.mock import AsyncMock
import pytest
from nexus_ai.agent.runtime import AgentRuntime
from nexus_ai.agent.models import Task, TaskStep, TaskStatus, TaskStepStatus
from nexus_ai.agent.checkpoints import CheckpointManager
from nexus_ai.agent.goal_recovery import continue_after_failure
from test_execution_recovery import Script, call, no_learning


@pytest.mark.asyncio
async def test_final_contract_failure_repairs_same_task_without_user_next(tmp_path, no_learning):
    workspace = tmp_path / 'work'
    workspace.mkdir()
    provider = Script([call('write_file', {'path': 'result.txt', 'content': 'wrong'}),
        {'type': 'FINAL_ANSWER', 'proposed_result': 'Done'},
        [{'step_name': 'Correct requested output', 'description': 'Write the exact required result',
          'verification_rules': [{'rule_type': 'file_content_equals', 'parameters': {'path': 'result.txt', 'content': 'required'}}]}],
        call('write_file', {'path': 'result.txt', 'content': 'required'})])
    runtime = AgentRuntime(provider, CheckpointManager(str(tmp_path / 'tasks.db')))
    task = await runtime.create_task('Write result.txt containing required', str(workspace),
        file_outcome_contract={'expected_outputs': {'result.txt': 'required'}})
    # Isolate the goal-recovery layer from the inline self-repair layer (covered elsewhere).
    task.max_repair_attempts = 0
    task.steps = [TaskStep(task_id=task.id, sequence_num=1, name='Write', description='Write output',
        verification_rules=[{'rule_type': 'file_exists', 'parameters': {'path': 'result.txt'}}])]
    task.status = TaskStatus.READY
    runtime.checkpoints.save_task(task)
    result = await runtime.run_task(task.id)
    assert result.id == task.id and result.status == TaskStatus.COMPLETED
    assert (workspace / 'result.txt').read_text() == 'required'
    assert result.file_outcome_result['passed']
    assert result.recovery_count == 1
    assert 'Final outcome verification failed' in result.recovery_history[0]['reason']
    saved = runtime.checkpoints.get_task(task.id)
    assert saved.recovery_count == 1 and saved.recovery_history[0]['status'] == 'RESUMED'
    assert len(provider.requests) == 4


@pytest.fixture
def failed_context(tmp_path):
    from nexus_ai.agent.orchestrator import AgentOrchestrator
    context = AgentOrchestrator(Script([]), CheckpointManager(str(tmp_path / 'tasks.db')))
    task = Task(objective='Complete requested artifact', status=TaskStatus.FAILED, error='Final verification failed: missing result')
    task.steps = [TaskStep(task_id=task.id, sequence_num=1, name='Attempt', description='Attempt work', status=TaskStepStatus.FAILED)]
    context.checkpoints.save_task(task)
    context.planner.replan = AsyncMock(return_value=[{'step_name': 'Repair', 'description': 'Inspect and repair the missing result', 'verification_rules': []}])
    return context, task


@pytest.mark.asyncio
async def test_repeated_no_progress_is_bounded_and_audited(failed_context):
    context, task = failed_context
    for _ in range(2):
        assert await continue_after_failure(context, task)
        task.status = TaskStatus.FAILED
        task.error = 'Still missing result'
    assert not await continue_after_failure(context, task)
    assert 'no new observable progress' in task.error
    assert context.planner.replan.await_count == 2
    assert task.recovery_history[0]['steps'][0]['status'] == 'FAILED'


@pytest.mark.asyncio
@pytest.mark.parametrize('stop', ['budget', 'permission', 'rejected', 'cancelled', 'paused', 'approval'])
async def test_real_stop_conditions_do_not_recover(failed_context, stop):
    context, task = failed_context
    if stop == 'budget': task.iteration_count = task.budget.max_iterations
    elif stop == 'permission': task.error = 'Permission denied'
    elif stop == 'rejected': task.continuation_stop_reason = 'user_rejected_action'
    else: task.status = {'cancelled': TaskStatus.CANCELLED, 'paused': TaskStatus.PAUSED, 'approval': TaskStatus.WAITING_FOR_APPROVAL}[stop]
    assert not await continue_after_failure(context, task)
    context.planner.replan.assert_not_awaited()


@pytest.mark.asyncio
async def test_pause_during_replanning_prevents_automatic_execution(failed_context):
    context, task = failed_context
    async def replan(*args):
        await context.pause_task(task.id)
        return [{'description': 'Do work', 'verification_rules': []}]
    context.planner.replan = replan
    assert not await continue_after_failure(context, task)
    assert task.status == TaskStatus.PAUSED
    assert task.recovery_history[-1]['status'] == 'SUSPENDED'


@pytest.mark.asyncio
async def test_malformed_initial_plan_can_recover_without_another_user_message(tmp_path, no_learning):
    bad = [{'description': 'Attempt', 'verification_rules': [{'rule_type': 'invented_check'}]}]
    repair = [{'description': 'Write exact requested content', 'verification_rules': [
        {'rule_type': 'file_content_equals', 'parameters': {'path': 'result.txt', 'content': 'correct'}}]}]
    provider = Script([bad, bad, repair, call('write_file', {'path': 'result.txt', 'content': 'correct'})])
    runtime = AgentRuntime(provider, CheckpointManager(str(tmp_path / 'tasks.db')))
    task = await runtime.create_task('Write result.txt containing correct', str(tmp_path))
    task.skill_selection_done = True
    runtime.checkpoints.save_task(task)
    result = await runtime.run_task(task.id)
    assert result.status == TaskStatus.COMPLETED and result.recovery_count == 1
    assert result.execution_elapsed_seconds > 0
    assert len(provider.requests) == 4


@pytest.mark.asyncio
async def test_teacher_is_used_once_only_when_already_enabled(failed_context):
    context, task = failed_context
    task.teacher_enabled = True
    async def consult(*args):
        task.teacher_consultations.append({'status': 'ANSWERED', 'guidance': 'Inspect and correct the output'})
    context.executor._consult_teacher = AsyncMock(side_effect=consult)
    assert await continue_after_failure(context, task)
    context.executor._consult_teacher.assert_not_awaited()
    task.status = TaskStatus.FAILED
    assert await continue_after_failure(context, task)
    assert context.executor._consult_teacher.await_count == 1
    task.status = TaskStatus.FAILED
    assert not await continue_after_failure(context, task)
    assert context.executor._consult_teacher.await_count == 1


@pytest.mark.asyncio
async def test_waiting_time_does_not_consume_active_execution_budget(failed_context):
    import time
    context, task = failed_context
    task.execution_started_at = time.time() - 100000
    task.execution_elapsed_seconds = 1
    assert await continue_after_failure(context, task)
    task.status = TaskStatus.FAILED
    task.execution_elapsed_seconds = task.budget.max_time_seconds
    assert not await continue_after_failure(context, task)
    assert 'budget exhausted' in task.error


@pytest.mark.asyncio
async def test_repair_plan_cannot_weaken_caller_exact_output_check(tmp_path, no_learning):
    workspace = tmp_path / 'work'
    workspace.mkdir()
    provider = Script([call('write_file', {'path': 'result.txt', 'content': 'wrong'}),
        {'type': 'FINAL_ANSWER', 'proposed_result': 'Done'},
        [{'description': 'Inspect result.txt', 'verification_rules': [{'rule_type': 'file_exists', 'parameters': {'path': 'result.txt'}}]}],
        {'type': 'FINAL_ANSWER', 'proposed_result': 'The file exists'},
        call('write_file', {'path': 'result.txt', 'content': 'required'})])
    runtime = AgentRuntime(provider, CheckpointManager(str(tmp_path / 'tasks.db')))
    task = await runtime.create_task('Write result.txt containing required', str(workspace),
        file_outcome_contract={'expected_outputs': {'result.txt': 'required'}})
    task.skill_selection_done = True
    task.max_repair_attempts = 0
    task.steps = [TaskStep(task_id=task.id, sequence_num=1, name='Write', description='Write output',
        verification_rules=[{'rule_type': 'file_exists', 'parameters': {'path': 'result.txt'}}])]
    task.status = TaskStatus.READY
    runtime.checkpoints.save_task(task)
    result = await runtime.run_task(task.id)
    assert result.status == TaskStatus.COMPLETED
    assert len(provider.requests) == 5
    assert any(rule.rule_type == 'file_content_equals' for rule in result.steps[-1].verification_rules)
    prompt = provider.requests[-1].messages[0].content
    assert 'required' in prompt and 'bytes_written' in prompt
    assert prompt.index('OBSERVATIONS & RECENT RESULTS') < prompt.index('Available System Tools')


@pytest.mark.asyncio
async def test_model_requested_replans_share_no_progress_limits(tmp_path, no_learning):
    replan = {'type': 'REPLAN', 'replan_reason': 'Try a changed approach'}
    plan = [{'description': 'Inspect and perform original work', 'verification_rules': []}]
    provider = Script([replan, plan, replan, plan, replan])
    runtime = AgentRuntime(provider, CheckpointManager(str(tmp_path / 'tasks.db')))
    task = await runtime.create_task('Complete original work', str(tmp_path))
    task.skill_selection_done = True
    task.steps = [TaskStep(task_id=task.id, sequence_num=1, name='Work', description='Perform original work')]
    task.status = TaskStatus.READY
    runtime.checkpoints.save_task(task)
    result = await runtime.run_task(task.id)
    assert result.status == TaskStatus.FAILED
    assert result.recovery_count == 2
    assert result.iteration_count == 3
    assert 'no new observable progress' in result.error
    assert len(provider.requests) == 5
