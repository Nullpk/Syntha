import asyncio
from types import SimpleNamespace

import pytest

from nexus_ai.agent.models import Task, TaskStep, TaskStatus, AgentDecision, AgentDecisionType
from nexus_ai.agent.teacher_assistance import TeacherAssistance
from nexus_ai.agent.executor import StepExecutor
from nexus_ai.providers.base import ChatResponse


class Store:
    def __init__(self):
        self.saved = []

    def save_task(self, task):
        self.saved.append(task.model_dump(mode='json'))


def setup_case(handler):
    store = Store()
    teacher = SimpleNamespace(chat=handler)
    service = TeacherAssistance({'teacher': teacher}, store, timeout=0.05)
    task = Task(objective='Produce the requested artifact', teacher_enabled=True,
                teacher_provider_id='teacher', teacher_model='test-model', status=TaskStatus.RUNNING)
    step = TaskStep(task_id=task.id, sequence_num=0, name='Create', description='Create artifact')
    return service, task, step, store


@pytest.mark.asyncio
async def test_advice_is_checkpointed_once_and_does_not_complete_task():
    calls = []
    async def answer(request):
        calls.append(request)
        assert store.saved[-1]['teacher_consultations'][0]['status'] == 'REQUESTED'
        return ChatResponse(model='actual-teacher', content='Inspect the error, then correct the path.', usage={'total_tokens': 15})
    service, task, step, store = setup_case(answer)
    assert (await service.consult(task, step, 'How do I fix this?'))['success']
    assert not (await service.consult(task, step, 'Again'))['success']
    assert len(calls) == 1
    assert calls[0].metadata['single_attempt']
    assert task.status == TaskStatus.RUNNING
    assert task.teacher_consultations[0]['model'] == 'actual-teacher'
    assert task.final_result is None
    # Simulate restart using the serialized task, retaining the reservation.
    restored = Task.model_validate({**store.saved[-1], 'policy': task.policy})
    assert not (await service.consult(restored, step, 'Retry after restart'))['success']
    assert len(calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('failure', ['error', 'timeout'])
async def test_failed_consultation_is_honest_and_not_retried(failure):
    async def answer(request):
        if failure == 'timeout':
            await asyncio.sleep(1)
        return ChatResponse(model='error', content='private upstream details')
    service, task, step, store = setup_case(answer)
    result = await service.consult(task, step, 'Help')
    assert not result['success']
    assert task.teacher_consultations[0]['status'] == 'FAILED'
    assert 'private' not in str(task.teacher_consultations)
    assert not (await service.consult(task, step, 'Retry'))['success']


@pytest.mark.asyncio
async def test_disabled_teacher_never_contacts_provider():
    async def answer(request):
        raise AssertionError('Must not contact provider')
    service, task, step, store = setup_case(answer)
    task.teacher_enabled = False
    assert not (await service.consult(task, step, 'Help'))['success']
    assert not task.teacher_consultations


@pytest.mark.asyncio
async def test_pause_during_teacher_wait_is_preserved():
    async def answer(request):
        task.status = TaskStatus.PAUSED
        return ChatResponse(model='teacher', content='Useful advice')
    service, task, step, store = setup_case(answer)
    await service.consult(task, step, 'Help')
    assert task.status == TaskStatus.PAUSED


@pytest.mark.asyncio
async def test_interrupted_request_keeps_reservation():
    entered = asyncio.Event()
    async def answer(request):
        entered.set()
        await asyncio.Event().wait()
    service, task, step, store = setup_case(answer)
    pending = asyncio.create_task(service.consult(task, step, 'Help'))
    await entered.wait()
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending
    assert task.teacher_consultations[0]['status'] == 'INTERRUPTED'
    assert not (await service.consult(task, step, 'Retry'))['success']


@pytest.mark.asyncio
async def test_blocked_student_receives_guidance_and_decides_again():
    async def answer(request):
        return ChatResponse(model='teacher', content='Use the correct path.')
    service, task, step, store = setup_case(answer)
    executor = StepExecutor(None)
    executor.teacher_assistance = service
    observations = []
    async def decide(step, task, context):
        observations.append(list(context))
        if len(observations) == 1:
            return AgentDecision(type=AgentDecisionType.BLOCKED, blocked_reason='Wrong path')
        return AgentDecision(type=AgentDecisionType.BLOCKED, blocked_reason='Still blocked')
    executor._decide_next_action = decide
    await executor.execute_step(step, task)
    assert len(observations) == 2
    assert observations[1][-1]['guidance'] == 'Use the correct path.'
    assert len(task.teacher_consultations) == 1
    assert step.status.value == 'FAILED'


@pytest.mark.asyncio
@pytest.mark.parametrize('success', [True, False])
async def test_consultation_text_reaches_actual_student_prompt(success):
    captured = []
    async def chat(request):
        captured.append(request)
        return ChatResponse(model='student', content='{"type":"BLOCKED","blocked_reason":"test"}')
    task = Task(objective='Create an artifact')
    step = TaskStep(task_id=task.id, sequence_num=0, name='Create', description='Create artifact')
    executor = StepExecutor(SimpleNamespace(chat=chat))
    await executor._decide_next_action(step, task, [{
        'type': 'teacher_consultation', 'success': success,
        'guidance': 'Use the verified destination path.', 'error': 'Teacher timed out.'}])
    prompt = '\n'.join(m.content for m in captured[0].messages)
    assert ('Use the verified destination path.' if success else 'Teacher timed out.') in prompt
    assert '[TEACHER GUIDANCE, NOT VERIFIED OUTCOME]' in prompt
