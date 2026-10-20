import asyncio
import json
import threading
import sys
from types import SimpleNamespace

import pytest

from nexus_ai.agent.runtime import AgentRuntime
from nexus_ai.agent.checkpoints import CheckpointManager
from nexus_ai.agent.models import TaskStatus
from nexus_ai.providers.base import LLMProvider, ChatResponse, ChatRequest, ChatMessage
from nexus_ai.providers.inference_queue import InferenceQueue, InferenceQueueFull
from nexus_ai.providers.nullpk_provider import NullpkProvider


class ArtifactProvider(LLMProvider):
    def __init__(self, identity, hold=False):
        self.identity, self.hold = identity, hold
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.models, self.actions = [], 0

    @property
    def id(self):
        return self.identity

    @property
    def name(self):
        return self.identity

    def supports_tools(self):
        return True

    async def list_models(self):
        return []

    async def stream_chat(self, request):
        yield (await self.chat(request)).content

    async def chat(self, request):
        self.models.append(request.model)
        if 'Break down' in request.messages[0].content:
            content = [{'step_name': 'Write artifact', 'description': 'Create result.txt',
                        'expected_artifacts': ['result.txt']}]
        else:
            self.entered.set()
            if self.hold:
                await self.release.wait()
            self.actions += 1
            if self.actions == 1:
                content = {'type': 'TOOL_CALL', 'tool_calls': [
                    {'tool_name': 'write_file', 'arguments': {'path': 'result.txt', 'content': self.identity}}]}
            else:
                content = {'type': 'FINAL_ANSWER', 'proposed_result': 'Artifact written'}
        return ChatResponse(model=request.model, content=json.dumps(content))


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    # Exercise real tools/checkpoints, but never add test data to live learning stores.
    from nexus_ai.forge.distillation import forge
    from nexus_ai.forge.trajectories import trajectory_recorder
    monkeypatch.setattr(forge, 'capture_trajectory', lambda *a, **k: None)
    monkeypatch.setattr(trajectory_recorder, 'record_trajectory', lambda *a, **k: None)
    return AgentRuntime(ArtifactProvider('default'), CheckpointManager(str(tmp_path / 'tasks.db')))


@pytest.mark.asyncio
async def test_concurrent_tasks_keep_provider_model_and_artifacts(runtime, tmp_path):
    a, b = ArtifactProvider('alpha', True), ArtifactProvider('beta')
    wa, wb = tmp_path / 'a', tmp_path / 'b'
    wa.mkdir()
    wb.mkdir()
    ta = await runtime.create_task('write alpha', str(wa), 'model-a', provider=a)
    tb = await runtime.create_task('write beta', str(wb), 'model-b', provider=b)
    first = runtime.start_task(ta.id)
    await asyncio.wait_for(a.entered.wait(), 3)
    runtime.set_provider(ArtifactProvider('changed-default'))
    second = await asyncio.wait_for(runtime.run_task(tb.id), 3)
    assert second.status == TaskStatus.COMPLETED
    assert not first.done()
    a.release.set()
    assert (await first).status == TaskStatus.COMPLETED
    assert (wa / 'result.txt').read_text() == 'alpha'
    assert (wb / 'result.txt').read_text() == 'beta'
    assert set(a.models) == {'model-a'}
    assert set(b.models) == {'model-b'}


@pytest.mark.asyncio
async def test_duplicate_start_executes_once_and_cancel_prevents_tools(runtime, tmp_path):
    provider = ArtifactProvider('held', True)
    task = await runtime.create_task('write held', str(tmp_path), provider=provider)
    job = runtime.start_task(task.id)
    assert runtime.start_task(task.id) is job
    await asyncio.wait_for(provider.entered.wait(), 3)
    await runtime.cancel_task(task.id)
    provider.release.set()
    assert (await job).status == TaskStatus.CANCELLED
    assert not (tmp_path / 'result.txt').exists()
    assert runtime.get_task(task.id).status == TaskStatus.CANCELLED


@pytest.mark.asyncio
async def test_pause_stops_live_task_and_resume_uses_same_provider(runtime, tmp_path):
    provider = ArtifactProvider('held', True)
    task = await runtime.create_task('write held', str(tmp_path), provider=provider)
    job = runtime.start_task(task.id)
    await asyncio.wait_for(provider.entered.wait(), 3)
    await runtime.pause_task(task.id)
    provider.release.set()
    assert (await job).status == TaskStatus.PAUSED
    assert not (tmp_path / 'result.txt').exists()
    # The discarded model decision did not execute its tool. Reset scripted action index.
    provider.actions = 0
    assert (await runtime.resume_task(task.id)).status == TaskStatus.COMPLETED
    assert (tmp_path / 'result.txt').read_text() == 'held'


@pytest.mark.asyncio
async def test_background_exception_is_persisted(runtime, tmp_path, monkeypatch):
    task = await runtime.create_task('fail', str(tmp_path))

    async def fail(unused):
        raise RuntimeError('worker exploded')
    monkeypatch.setattr(runtime._context(task.id), 'run_task', fail)
    with pytest.raises(RuntimeError, match='worker exploded'):
        await runtime.run_task(task.id)
    assert runtime.get_task(task.id).status == TaskStatus.FAILED
    assert 'worker exploded' in runtime.get_task(task.id).error


@pytest.mark.asyncio
async def test_provider_identity_survives_restart(runtime, tmp_path):
    provider = ArtifactProvider('alpha')
    task = await runtime.create_task('recover', str(tmp_path), 'pinned-model', provider=provider)
    recovered = AgentRuntime(ArtifactProvider('wrong'), runtime.checkpoints)
    recovered.register_providers({'alpha': provider})
    assert (await recovered.run_task(task.id)).status == TaskStatus.COMPLETED
    assert set(provider.models) == {'pinned-model'}


@pytest.mark.asyncio
async def test_cancelled_inference_keeps_native_slot_until_thread_finishes():
    queue = InferenceQueue(capacity=2)
    entered, release, second_entered = threading.Event(), threading.Event(), threading.Event()

    def first():
        entered.set()
        assert release.wait(5)

    try:
        caller = asyncio.create_task(queue.run(first))
        assert await asyncio.to_thread(entered.wait, 3)
        second = queue.submit(second_entered.set)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        with pytest.raises(InferenceQueueFull):
            queue.submit(lambda: None)
        assert not second_entered.is_set()
        release.set()
        await asyncio.wrap_future(second)
        assert second_entered.is_set()
    finally:
        release.set()
        queue.shutdown()


def test_reload_is_deferred_and_missing_3b_does_not_select_15b(tmp_path):
    (tmp_path / 'nullpk-1.5b.gguf').touch()
    provider = NullpkProvider(str(tmp_path))
    sentinel = object()
    provider.llama_engine = sentinel
    provider.reload_engine()
    assert provider.llama_engine is sentinel
    assert provider._reload_requested.is_set()
    assert provider._get_target_path('nullpk-3b').endswith('nullpk-3b.gguf')
    assert provider._get_target_path('default').endswith('nullpk-3b.gguf')


@pytest.fixture
def native_provider(tmp_path, monkeypatch):
    """Real provider and queue around a controlled native engine boundary."""
    from nexus_ai.providers import nullpk_provider as module
    from nexus_ai.agent.context_manager import context_manager
    queue = InferenceQueue(capacity=3)
    entered, release = threading.Event(), threading.Event()
    engines = []

    class Engine:
        def __init__(self, **kwargs):
            engines.append(self)

        def n_ctx(self):
            return 8192

        def create_chat_completion(self, messages, stream=False, **kwargs):
            text = messages[-1]['content']
            if stream:
                def tokens():
                    yield {'choices': [{'delta': {'content': text}}]}
                    entered.set()
                    assert release.wait(5)
                    yield {'choices': [{'delta': {'content': 'done'}}]}
                return tokens()
            if text == 'hold':
                entered.set()
                assert release.wait(5)
            return {'choices': [{'message': {'content': text}}], 'usage': {}}

    monkeypatch.setitem(sys.modules, 'llama_cpp', SimpleNamespace(Llama=Engine, llama_supports_gpu_offload=lambda: False))
    monkeypatch.setattr(module, 'local_inference_queue', queue)
    monkeypatch.setattr(context_manager, 'budget_messages', lambda **kw: (kw['messages'], {}))
    (tmp_path / 'nullpk-3b.gguf').touch()
    provider = NullpkProvider(str(tmp_path))
    # Keep release boundary observable without torch allocator side effects.
    def release_engine():
        provider.llama_engine = None
        provider._loaded_path = provider._loaded_adapter_path = None
    monkeypatch.setattr(provider, '_release_engine', release_engine)
    yield provider, entered, release, engines
    release.set()
    queue.shutdown()


def request(text):
    return ChatRequest(model='nullpk-3b', messages=[ChatMessage(role='user', content=text)], max_tokens=8)


@pytest.mark.asyncio
async def test_provider_serializes_reload_after_active_generation(native_provider):
    provider, entered, release, engines = native_provider
    first = asyncio.create_task(provider.chat(request('hold')))
    assert await asyncio.to_thread(entered.wait, 3)
    original = provider.llama_engine
    provider.reload_engine()
    assert provider.llama_engine is original
    second = asyncio.create_task(provider.chat(request('second')))
    release.set()
    a, b = await asyncio.gather(first, second)
    assert a.content == 'hold' and b.content == 'second'
    assert len(engines) == 2
    assert provider._loaded_path.endswith('nullpk-3b.gguf')


@pytest.mark.asyncio
async def test_stream_close_keeps_native_work_serialized(native_provider):
    provider, entered, release, engines = native_provider
    stream = provider.stream_chat(request('stream'))
    assert await anext(stream) == 'stream'
    assert await asyncio.to_thread(entered.wait, 3)
    await stream.aclose()
    next_request = asyncio.create_task(provider.chat(request('next')))
    await asyncio.sleep(0)
    assert not next_request.done()
    release.set()
    assert (await next_request).content == 'next'
    assert len(engines) == 1


@pytest.mark.asyncio
async def test_shutdown_pauses_jobs_without_executing_pending_tool(runtime, tmp_path):
    provider = ArtifactProvider('held', True)
    task = await runtime.create_task('write held', str(tmp_path), provider=provider)
    job = runtime.start_task(task.id)
    await asyncio.wait_for(provider.entered.wait(), 3)
    stopping = asyncio.create_task(runtime.shutdown())
    await asyncio.sleep(0)
    provider.release.set()
    await stopping
    assert (await job).status == TaskStatus.PAUSED
    assert not (tmp_path / 'result.txt').exists()
    with pytest.raises(RuntimeError, match='shutting down'):
        runtime.start_task(task.id)


@pytest.mark.asyncio
async def test_completed_task_cannot_be_reexecuted_or_changed_by_controls(runtime, tmp_path):
    provider = ArtifactProvider('done')
    task = await runtime.create_task('write once', str(tmp_path), provider=provider)
    assert (await runtime.run_task(task.id)).status == TaskStatus.COMPLETED
    calls = len(provider.models)
    assert (await runtime.run_task(task.id)).status == TaskStatus.COMPLETED
    assert (await runtime.pause_task(task.id)).status == TaskStatus.COMPLETED
    assert (await runtime.cancel_task(task.id)).status == TaskStatus.COMPLETED
    assert len(provider.models) == calls
