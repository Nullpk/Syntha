import os
import json
import time
import logging
from typing import Dict, Any, List, Optional
from nexus_ai.agent.models import Task, TaskStatus, TaskStep, TaskStepStatus, Observation
from nexus_ai.agent.opencode_engine import (
    OpenCodeEngineClient, OpenCodeCapabilityState, OpenCodeEngineError, OpenCodeErrorCode
)
from nexus_ai.agent.events import event_bus
from nexus_ai.tools.schemas import ToolResult
from nexus_ai.agent.verifier import outcome_verifier, VerificationStatus

logger = logging.getLogger("nexus.agent.opencode_adapter")

class OpenCodeAdapter:
    """
    Coding Agent Adapter connecting the real OpenCode Engine Client
    to the Nexus mission lifecycle, permissions, and outcome verifier.
    """
    def __init__(self, client: Optional[OpenCodeEngineClient] = None):
        self.client = client or OpenCodeEngineClient()

    async def initialize(self) -> Dict[str, Any]:
        return await self.client.detect_capability()

    async def check_readiness(self, workspace_root: Optional[str] = None) -> Dict[str, Any]:
        return await self.client.detect_capability(workspace_root=workspace_root)

    async def create_session(self, task: Task) -> str:
        """
        Creates an OpenCode workspace session and associates it with the Nexus Task.
        Enforces workspace permission and boundaries.
        """
        if not task.workspace_root:
            raise OpenCodeEngineError(
                "OpenCode coding agent requires a valid workspace_root.",
                error_code=OpenCodeErrorCode.WORKSPACE_INVALID,
                task_id=task.id
            )

        # Enforce workspace security containment
        from nexus_ai.security.permissions import PermissionEngine
        resolved_workspace = PermissionEngine.validate_path_within_workspace(task.workspace_root, task.workspace_root)
        if not os.path.exists(resolved_workspace) or not os.path.isdir(resolved_workspace):
            raise OpenCodeEngineError(
                f"Authorized workspace root does not exist: {resolved_workspace}",
                error_code=OpenCodeErrorCode.WORKSPACE_INVALID,
                task_id=task.id
            )

        session_data = await self.client.create_session(
            workspace_root=resolved_workspace,
            title=f"Nexus Mission: {task.objective[:40]}"
        )
        session_id = session_data.get("id") or session_data.get("sessionID")
        if not session_id:
            raise OpenCodeEngineError(
                f"OpenCode server response missing session ID: {session_data}",
                error_code=OpenCodeErrorCode.SESSION_CREATION_FAILED,
                task_id=task.id
            )

        task.engine_session_id = session_id
        return session_id

    async def execute_step(
        self,
        task: Task,
        step: TaskStep,
        instruction: Optional[str] = None
    ) -> TaskStep:
        """
        Executes a coding turn in the active OpenCode session.
        Streams execution observations and diffs back to the Nexus task.
        """
        if not task.engine_session_id:
            task.engine_session_id = await self.create_session(task)

        prompt_text = instruction or f"Task Step: {step.name}. {step.description}"
        model_provider = task.selected_provider or "ollama"
        model_id = task.selected_model or "qwen2.5-coder:latest"

        step.status = TaskStepStatus.RUNNING
        step.started_at = time.time()

        try:
            result = await self.client.send_prompt(
                session_id=task.engine_session_id,
                instruction=prompt_text,
                model_provider=model_provider,
                model_id=model_id,
                agent="coder"
            )

            # Retrieve diffs resulting from execution
            diffs = []
            try:
                diffs = await self.client.get_session_diff(task.engine_session_id)
            except Exception as diff_err:
                logger.warning(f"Notice: Failed to fetch diff for session {task.engine_session_id}: {diff_err}")

            # Record tool invocation and tool result on step
            from nexus_ai.tools.schemas import ToolInvocation
            invocation = ToolInvocation(
                tool_name="opencode_execute",
                arguments={"instruction": prompt_text, "model": f"{model_provider}/{model_id}"},
                task_id=task.id,
                step_id=step.id
            )
            step.tool_invocations.append(invocation)

            tr = ToolResult(
                invocation_id=invocation.id,
                tool_name="opencode_execute",
                output={"reply": result.get("reply") or result.get("content") or str(result), "diffs": diffs},
                success=True
            )
            step.tool_results.append(tr)

            # Record observation in task
            task.observations.append(Observation(
                step_id=step.id,
                tool_name="opencode_execute",
                parameters={"instruction": prompt_text, "model": f"{model_provider}/{model_id}"},
                output=tr.output,
                success=True
            ))

            step.status = TaskStepStatus.COMPLETED
            step.completed_at = time.time()
            return step

        except OpenCodeEngineError as engine_err:
            step.status = TaskStepStatus.FAILED
            step.error = engine_err.message
            step.completed_at = time.time()
            from nexus_ai.tools.schemas import ToolInvocation
            inv_id = step.tool_invocations[-1].id if step.tool_invocations else f"call_{int(time.time()*1000)}"
            tr = ToolResult(
                invocation_id=inv_id,
                tool_name="opencode_execute",
                error=engine_err.message,
                success=False
            )
            step.tool_results.append(tr)
            task.observations.append(Observation(
                step_id=step.id,
                tool_name="opencode_execute",
                parameters={"instruction": prompt_text},
                error=engine_err.message,
                success=False
            ))
            raise

    async def get_diff(self, session_id: str) -> List[Dict[str, Any]]:
        return await self.client.get_session_diff(session_id)

    async def cancel(self, session_id: str) -> bool:
        return await self.client.abort_session(session_id)

    async def reconcile_session(self, task: Task) -> Dict[str, Any]:
        """
        Reconnects to an existing OpenCode session during process restart recovery.
        """
        if not task.engine_session_id:
            return {"status": "NO_SESSION"}
        try:
            session_info = await self.client.get_session(task.engine_session_id)
            return {"status": "ACTIVE", "session": session_info}
        except OpenCodeEngineError as e:
            if e.error_code == OpenCodeErrorCode.SESSION_LOST:
                return {"status": "LOST", "error": str(e)}
            return {"status": "UNREACHABLE", "error": str(e)}
