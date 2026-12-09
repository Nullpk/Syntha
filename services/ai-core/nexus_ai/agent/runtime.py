import asyncio
import logging
import time
from nexus_ai.agent.models import TaskStatus
from nexus_ai.agent.orchestrator import AgentOrchestrator
from nexus_ai.agent.checkpoints import checkpoint_manager
from nexus_ai.tools.registry import tool_registry
from nexus_ai.tools.dispatcher import tool_dispatcher
from nexus_ai.providers.nullpk_provider import NullpkProvider
from nexus_ai.providers.base import LLMProvider
from nexus_ai.agent.teacher_assistance import TeacherAssistance
from nexus_ai.agent.teacher_controller import teacher_controller

logger = logging.getLogger('nexus.agent.runtime')


class TaskProvider(LLMProvider):
    """Pin every planning/execution request to this task's model."""
    def __init__(self, provider, model):
        self.provider, self.model = provider, model

    @property
    def id(self):
        return self.provider.id

    @property
    def name(self):
        return self.provider.name

    async def chat(self, request):
        return await self.provider.chat(request.model_copy(update={'model': self.model}))

    async def stream_chat(self, request):
        async for chunk in self.provider.stream_chat(request.model_copy(update={'model': self.model})):
            yield chunk

    async def list_models(self):
        return await self.provider.list_models()

    def supports_tools(self):
        return self.provider.supports_tools()


class AgentRuntime:
    def __init__(self, default_provider=None, checkpoints=None, max_running_tasks=4):
        self.provider = default_provider or NullpkProvider(preferred_model='nullpk-3b')
        self.checkpoints = checkpoints or checkpoint_manager
        self.providers = {self.provider.id: self.provider}
        self._contexts, self._running_tasks, self._task_locks = {}, {}, {}
        # Control operations (pause/cancel) must never wait on the execution lock held by a
        # running job; they flip cooperative flags on the live orchestrator instead.
        self._control_locks = {}
        if max_running_tasks < 1:
            raise ValueError('max_running_tasks must be positive')
        self._run_slots = asyncio.Semaphore(max_running_tasks)
        self._accepting = True
        self.tools, self.dispatcher = tool_registry, tool_dispatcher

    def register_providers(self, providers):
        self.providers.update(providers)
        if 'nullpk' in providers:
            self.provider = providers['nullpk']

    def set_provider(self, provider):
        """Compatibility: changes only the default for NEW tasks."""
        self.provider = provider
        self.providers[provider.id] = provider

    def _context(self, task_id):
        if task_id not in self._contexts:
            task = self.checkpoints.get_task(task_id)
            if not task:
                raise ValueError(f'Task {task_id} not found')
            if task.selected_provider:
                provider_id = task.selected_provider
            elif task.selected_model.startswith('nullpk'):
                provider_id = 'nullpk'
            elif task.selected_model.startswith('opencode'):
                provider_id = 'opencode' if 'opencode' in self.providers else task.selected_model
            else:
                provider_id = task.selected_model
            provider = self.providers.get(provider_id)
            if provider is None:
                raise ValueError(f'Provider {provider_id!r} for recovered task is unavailable')
            self._contexts[task_id] = AgentOrchestrator(TaskProvider(provider, task.selected_model), self.checkpoints)
        self._contexts[task_id].executor.teacher_assistance = TeacherAssistance(self.providers, self.checkpoints)
        return self._contexts[task_id]

    async def create_task(self, objective, workspace_root=None, model='nullpk-3b',
                          mode='SUPERVISED', provider=None, conversation_id=None,
                          teacher_provider=None, teacher_id=None, training_mode=False, file_outcome_contract=None,
                          agent_engine=None):
        from nexus_ai.agent.file_contracts import prepare_file_contract
        contract = prepare_file_contract(workspace_root, file_outcome_contract) if file_outcome_contract is not None else None
        selected = provider or self.provider
        self.providers[selected.id] = selected
        context = AgentOrchestrator(TaskProvider(selected, model), self.checkpoints)
        task = await context.create_task(objective, workspace_root, model, mode, conversation_id, agent_engine=agent_engine)
        context.executor.teacher_assistance = TeacherAssistance(self.providers, self.checkpoints)
        if teacher_provider is not None and training_mode:
            self.providers[teacher_provider.id] = teacher_provider
            selection = teacher_controller.resolve_teacher_selection(teacher_provider, teacher_id)
            task.teacher_enabled = True
            task.teacher_provider_id = teacher_provider.id
            task.teacher_model = selection.model_id
        task.file_outcome_contract = contract
        task.selected_provider = selected.id
        self.checkpoints.save_task(task)
        self._contexts[task.id] = context
        return task

    async def plan_task(self, task_id):
        async with self._task_locks.setdefault(task_id, asyncio.Lock()):
            if task_id in self._running_tasks:
                raise ValueError('Cannot replace the plan of a running task')
            return await self._context(task_id).plan_task(task_id)

    def start_task(self, task_id, operation='run_task', *args):
        """Track native background jobs and coalesce duplicate run requests."""
        if not self._accepting:
            raise RuntimeError('Agent runtime is shutting down')
        existing = self._running_tasks.get(task_id)
        if existing and not existing.done():
            return existing
        context = self._context(task_id)

        async def execute():
            async with self._task_locks.setdefault(task_id, asyncio.Lock()):
                task = self.checkpoints.get_task(task_id)
                if task.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED):
                    return task
                if operation == 'run_task' and task.status in (TaskStatus.PAUSED, TaskStatus.WAITING_FOR_APPROVAL):
                    return task
                try:
                    from nexus_ai.agent.planner import PlanValidationError
                    async def invoke(method, method_args=()):
                        try:
                            return await getattr(context, method)(task_id, *method_args)
                        except PlanValidationError as exc:
                            failed = context._live_task or self.checkpoints.get_task(task_id)
                            failed.status, failed.error = TaskStatus.FAILED, str(exc)
                            self.checkpoints.save_task(failed)
                            return failed
                    result = await invoke(operation, args)
                    from nexus_ai.agent.goal_recovery import continue_after_failure
                    while await continue_after_failure(context, result):
                        result = await invoke('run_task')
                    return result
                except Exception as exc:
                    failed = context._live_task or self.checkpoints.get_task(task_id)
                    failed.status, failed.error = TaskStatus.FAILED, f'{type(exc).__name__}: {exc}'
                    failed.updated_at = failed.completed_at = time.time()
                    self.checkpoints.save_task(failed)
                    logger.exception('Task %s failed', task_id)
                    raise

        async def scheduled():
            async with self._run_slots:
                return await execute()

        job = asyncio.create_task(scheduled(), name=f'nexus:{task_id}')
        self._running_tasks[task_id] = job

        def finished(completed):
            if self._running_tasks.get(task_id) is completed:
                self._running_tasks.pop(task_id, None)
                self._contexts.pop(task_id, None)
                lock = self._task_locks.get(task_id)
                if lock is not None and not lock.locked():
                    self._task_locks.pop(task_id, None)
            if not completed.cancelled():
                completed.exception()
        job.add_done_callback(finished)
        return job

    async def run_task(self, task_id):
        return await asyncio.shield(self.start_task(task_id))

    def _lock(self, task_id):
        return self._control_locks.setdefault(task_id, asyncio.Lock())

    async def pause_task(self, task_id):
        async with self._lock(task_id):
            return await self._context(task_id).pause_task(task_id)

    async def resume_task(self, task_id):
        current = self._running_tasks.get(task_id)
        if current and not current.done():
            await asyncio.shield(current)
        return await asyncio.shield(self.start_task(task_id, 'resume_task'))

    async def cancel_task(self, task_id):
        async with self._lock(task_id):
            return await self._context(task_id).cancel_task(task_id)

    async def approve_step(self, task_id, approval_id, approved):
        return await asyncio.shield(self.start_task(task_id, 'approve_and_resume', approval_id, approved))

    async def respond_approval(self, task_id, approval_id, approved):
        return await self.approve_step(task_id, approval_id, approved)

    async def recover_interrupted_tasks(self):
        interrupted = self.checkpoints.recover_interrupted_tasks()
        from nexus_ai.agent.models import AgentEngine
        from nexus_ai.agent.opencode_adapter import OpenCodeAdapter
        adapter = OpenCodeAdapter()
        for task in interrupted:
            if getattr(task, "agent_engine", AgentEngine.NATIVE) == AgentEngine.OPENCODE and task.engine_session_id:
                reconciliation = await adapter.reconcile_session(task)
                if reconciliation.get("status") == "LOST":
                    task.error = f"OpenCode session {task.engine_session_id} was lost during interruption."
                    self.checkpoints.save_task(task)
        return interrupted

    async def shutdown(self):
        self._accepting = False
        jobs = list(self._running_tasks.items())
        for task_id, job in jobs:
            if not job.done():
                await self.pause_task(task_id)
        await asyncio.gather(*(job for unused, job in jobs), return_exceptions=True)

    async def execute_continuous_task(self, objective, workspace_root=None, model='nullpk-3b',
                                      mode='SUPERVISED', conversation_id=None, provider=None,
                                      teacher_provider=None, teacher_id=None, training_mode=False, file_outcome_contract=None):
        task = await self.create_task(objective, workspace_root, model, mode, provider, conversation_id,
                                      teacher_provider, teacher_id, training_mode, file_outcome_contract)
        return await self.run_task(task.id)

    def get_task(self, task_id):
        return self.checkpoints.get_task(task_id)

    def list_tasks(self, limit=50):
        return self.checkpoints.list_tasks(limit)

    def get_pending_approvals(self, task_id=None):
        return self.checkpoints.get_pending_approvals(task_id)


agent_runtime = AgentRuntime()
