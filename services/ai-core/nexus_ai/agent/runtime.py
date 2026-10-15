import logging
from typing import Optional, Dict, Any, List

from nexus_ai.agent.models import Task, Checkpoint, ApprovalRequest
from nexus_ai.agent.orchestrator import AgentOrchestrator
from nexus_ai.agent.checkpoints import checkpoint_manager
from nexus_ai.tools.registry import tool_registry
from nexus_ai.tools.dispatcher import tool_dispatcher
from nexus_ai.providers.nullpk_provider import NullpkProvider
from nexus_ai.providers.base import LLMProvider

logger = logging.getLogger("nexus.agent.runtime")

class AgentRuntime:
    def __init__(self, default_provider: Optional[LLMProvider] = None):
        self.provider = default_provider or NullpkProvider()
        self.checkpoints = checkpoint_manager
        self.orchestrator = AgentOrchestrator(self.provider, self.checkpoints)
        self.tools = tool_registry
        self.dispatcher = tool_dispatcher

    def set_provider(self, provider: LLMProvider):
        self.provider = provider
        self.orchestrator.provider = provider
        self.orchestrator.planner.provider = provider
        self.orchestrator.executor.provider = provider

    async def create_task(
        self,
        objective: str,
        workspace_root: Optional[str] = None,
        model: str = "nullpk",
        mode: str = "SUPERVISED"
    ) -> Task:
        return await self.orchestrator.create_task(
            objective=objective,
            workspace_root=workspace_root,
            model=model,
            mode=mode
        )

    async def plan_task(self, task_id: str) -> Task:
        return await self.orchestrator.plan_task(task_id)

    async def run_task(self, task_id: str) -> Task:
        return await self.orchestrator.run_task(task_id)

    async def pause_task(self, task_id: str) -> Task:
        return await self.orchestrator.pause_task(task_id)

    async def resume_task(self, task_id: str) -> Task:
        return await self.orchestrator.resume_task(task_id)

    async def cancel_task(self, task_id: str) -> Task:
        return await self.orchestrator.cancel_task(task_id)

    async def approve_step(self, task_id: str, approval_id: str, approved: bool) -> Task:
        return await self.orchestrator.approve_and_resume(task_id, approval_id, approved)

    async def respond_approval(self, task_id: str, approval_id: str, approved: bool) -> Task:
        return await self.orchestrator.approve_and_resume(task_id, approval_id, approved)

    def recover_interrupted_tasks(self) -> List[Task]:
        return self.checkpoints.recover_interrupted_tasks()

    async def execute_continuous_task(
        self,
        objective: str,
        workspace_root: Optional[str] = None,
        model: str = "nullpk",
        mode: str = "SUPERVISED",
        conversation_id: Optional[str] = None
    ) -> Task:
        """
        Creates, plans, and immediately executes a continuous autonomous task to verified completion.
        """
        task = await self.orchestrator.create_task(
            objective=objective,
            workspace_root=workspace_root,
            model=model,
            mode=mode,
            conversation_id=conversation_id
        )
        task = await self.orchestrator.plan_task(task.id)
        task = await self.orchestrator.run_task(task.id)
        return task

    def get_task(self, task_id: str) -> Optional[Task]:
        return self.checkpoints.get_task(task_id)

    def list_tasks(self, limit: int = 50) -> List[Task]:
        return self.checkpoints.list_tasks(limit)

    def get_pending_approvals(self, task_id: Optional[str] = None) -> List[ApprovalRequest]:
        return self.checkpoints.get_pending_approvals(task_id)

# Global singleton runtime
agent_runtime = AgentRuntime()

