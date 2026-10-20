import json

import pytest

from nexus_ai.agent.checkpoints import CheckpointManager
from nexus_ai.agent.runtime import AgentRuntime
from nexus_ai.agent.models import TaskStep, TaskStatus, VerificationRule
from nexus_ai.agent.verifier import OutcomeVerifier
from nexus_ai.providers.base import LLMProvider, ChatResponse
from nexus_ai.tools.dispatcher import ToolDispatcher
from nexus_ai.tools.registry import ToolRegistry
from nexus_ai.tools.schemas import ToolInvocation, ToolDefinition


class Script(LLMProvider):
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    @property
    def id(self):
        return 'script'

    @property
    def name(self):
        return 'script'

    def supports_tools(self):
        return True

    async def list_models(self):
        return []

    async def stream_chat(self, request):
        yield (await self.chat(request)).content

    async def chat(self, request):
        self.requests.append(request)
        value = self.replies.pop(0) if self.replies else {'type': 'FINAL_ANSWER'}
        return ChatResponse(model=request.model, content=json.dumps(value))


def call(name, arguments):
    return {'type': 'TOOL_CALL', 'tool_calls': [{'tool_name': name, 'arguments': arguments}]}


@pytest.fixture
def no_learning(monkeypatch):
    from nexus_ai.forge.distillation import forge
    from nexus_ai.forge.trajectories import trajectory_recorder
    monkeypatch.setattr(forge, 'capture_trajectory', lambda *a, **kw: None)
    monkeypatch.setattr(trajectory_recorder, 'record_trajectory', lambda *a, **kw: None)


@pytest.mark.asyncio
async def test_optional_null_uses_declared_default_and_required_null_is_rejected(tmp_path):
    (tmp_path / 'input.txt').write_text('evidence')
    dispatcher = ToolDispatcher()
    invocation = ToolInvocation(tool_name='read_file', arguments={'path': 'input.txt', 'max_lines': None})
    result = await dispatcher.dispatch(invocation, workspace_root=str(tmp_path))
    assert result.success and result.output['content'] == 'evidence'
    assert invocation.arguments['max_lines'] == 1000
    missing = await dispatcher.dispatch(ToolInvocation(tool_name='write_file', arguments={'path': 'bad.txt', 'content': None}), workspace_root=str(tmp_path))
    assert not missing.success and missing.error_code == 'INVALID_ARGUMENTS'
    assert not (tmp_path / 'bad.txt').exists()


@pytest.mark.asyncio
async def test_wrong_type_is_feedback_instead_of_handler_crash(tmp_path):
    result = await ToolDispatcher().dispatch(ToolInvocation(tool_name='read_file', arguments={'path': 'input.txt', 'max_lines': True}), workspace_root=str(tmp_path))
    assert not result.success and result.error_code == 'INVALID_ARGUMENTS'
    assert 'integer' in result.error


@pytest.mark.asyncio
async def test_error_payload_is_never_reported_as_tool_success():
    registry = ToolRegistry()

    async def unavailable(args, workspace):
        return {'status': 'unavailable', 'error': 'Browser could not start'}
    registry.register(ToolDefinition(name='offline', description='test error status'), unavailable)
    result = await ToolDispatcher(registry).dispatch(ToolInvocation(tool_name='offline'))
    assert not result.success and not result.verified


@pytest.mark.asyncio
async def test_invalid_shape_then_missing_read_then_write_recovers_to_verified_completion(tmp_path, no_learning):
    provider = Script([call('read_file', ['result.txt']),
                       call('read_file', {'path': 'result.txt', 'max_lines': None}),
                       call('write_file', {'path': 'result.txt', 'content': 'verified literal'})])
    runtime = AgentRuntime(provider, CheckpointManager(str(tmp_path / 'tasks.db')))
    task = await runtime.create_task('Create the requested result', str(tmp_path))
    task.steps = [TaskStep(task_id=task.id, sequence_num=1, name='Create result', description='Write the literal result',
                           verification_rules=[VerificationRule(rule_type='file_content_equals', parameters={'path': 'result.txt', 'content': 'verified literal'})])]
    task.status = TaskStatus.READY
    runtime.checkpoints.save_task(task)
    result = await runtime.run_task(task.id)
    assert result.status == TaskStatus.COMPLETED
    assert len(provider.requests) == 3
    assert (tmp_path / 'result.txt').read_text() == 'verified literal'
    assert len(result.steps[0].tool_results) == 2
    assert result.steps[0].tool_results[0].error_code == 'NOT_FOUND'
    assert not result.steps[0].tool_results[0].success  # Failure stays in the audit history.
    assert 'JSON object' in provider.requests[1].messages[0].content


@pytest.mark.asyncio
async def test_invalid_tool_name_is_observed_without_crashing(tmp_path, no_learning):
    from nexus_ai.agent.executor import StepExecutor
    from nexus_ai.agent.models import Task
    provider = Script([call({'invalid': 'name'}, {}), call('write_file', {'path': 'ok.txt', 'content': 'OK'})])
    task = Task(objective='Write OK', workspace_root=str(tmp_path))
    step = TaskStep(task_id=task.id, sequence_num=1, name='Write', description='Write OK',
                    verification_rules=[VerificationRule(rule_type='file_content_equals', parameters={'path': 'ok.txt', 'content': 'OK'})])
    result = await StepExecutor(provider).execute_step(step, task)
    assert result.status.value == 'COMPLETED'
    assert task.observations[0].tool_name == 'invalid_tool_call'


def test_unrelated_success_and_caller_recovery_flag_cannot_hide_failure(tmp_path):
    (tmp_path / 'other.txt').write_text('other')
    rows = [{'tool': 'read_file', 'parameters': {'path': 'missing.txt'}, 'success': False, 'error_code': 'NOT_FOUND', '_recovered': True},
            {'tool': 'write_file', 'parameters': {'path': 'other.txt', 'content': 'other'}, 'success': True}]
    report = OutcomeVerifier().verify_trajectory_steps(rows, str(tmp_path))
    assert not report['verified']


def test_correct_file_content_is_required_not_just_existence(tmp_path):
    (tmp_path / 'result.txt').write_text('wrong')
    rule = VerificationRule(rule_type='file_content_equals', parameters={'path': 'result.txt', 'content': 'correct'})
    assert not OutcomeVerifier()._check_rule(rule, str(tmp_path)).passed
    (tmp_path / 'result.txt').write_text('correct')
    assert OutcomeVerifier()._check_rule(rule, str(tmp_path)).passed


@pytest.mark.asyncio
async def test_replanning_cannot_replace_original_result_constraint(tmp_path, no_learning):
    replacement = [{'step_name': 'Write another value', 'description': 'Write a replacement',
                    'verification_rules': [{'rule_type': 'file_content_equals', 'parameters': {'path': 'result.txt', 'content': 'wrong'}}]}]
    provider = Script([{'type': 'REPLAN', 'replan_reason': 'Try another approach'}, replacement,
                       call('write_file', {'path': 'result.txt', 'content': 'wrong'})])
    runtime = AgentRuntime(provider, CheckpointManager(str(tmp_path / 'tasks.db')))
    task = await runtime.create_task('Write the required value', str(tmp_path))
    required = VerificationRule(rule_type='file_content_equals', parameters={'path': 'result.txt', 'content': 'required'})
    task.steps = [TaskStep(task_id=task.id, sequence_num=1, name='Original', description='Write required value', verification_rules=[required])]
    task.status = TaskStatus.READY
    task.budget.max_iterations = 4
    task.budget.max_retries_per_step = 0
    runtime.checkpoints.save_task(task)
    result = await runtime.run_task(task.id)
    assert result.status != TaskStatus.COMPLETED
    assert required in result.final_verification_rules
