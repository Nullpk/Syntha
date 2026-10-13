import json
import re
import time
import logging
from typing import Dict, Any, List, Optional
from nexus_ai.agent.models import (
    Task, TaskStep, TaskStepStatus, TaskStatus,
    ApprovalRequest, VerificationResult
)
from nexus_ai.tools.schemas import ToolInvocation, ToolResult
from nexus_ai.tools.registry import tool_registry
from nexus_ai.tools.dispatcher import tool_dispatcher, ApprovalRequiredException
from nexus_ai.agent.verifier import outcome_verifier
from nexus_ai.agent.recovery import recovery_manager
from nexus_ai.agent.events import event_bus
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatMessage

logger = logging.getLogger("nexus.agent.executor")

class StepExecutor:
    def __init__(self, provider: LLMProvider):
        self.provider = provider

    async def execute_step(
        self,
        step: TaskStep,
        task: Task,
        is_retry: bool = False
    ) -> TaskStep:
        step.status = TaskStepStatus.RUNNING
        step.started_at = time.time()
        step.error = None

        await event_bus.publish(event_bus.subscribe_task_queue(task.id) if False else None or {
            "task_id": task.id, "type": "step_started", "step_id": step.id
        }) if False else None

        # Build prompt with available tools and step context
        tools_list = tool_registry.list_tools()
        tools_desc = "\n".join([f"- {t.name}: {t.description} (Parameters: {[p.name for p in t.parameters]})" for t in tools_list])

        system_prompt = f"""You are an Autonomous Agent Specialist ({step.assigned_specialist}) in Nexus AI OS.
Your current objective is: {task.objective}
Workspace: {task.workspace_root or 'Default'}

You are executing Step {step.sequence_num}: {step.name}
Description: {step.description}

Available Tools:
{tools_desc}

INSTRUCTIONS:
To invoke one or more tools to accomplish this step, output a strict JSON object with a 'tool_calls' array:
{{
  "tool_calls": [
    {{
      "tool_name": "tool_name_here",
      "arguments": {{ "arg1": "value1" }}
    }}
  ]
}}
If the step is purely informational or completed, you can output:
{{
  "tool_calls": [],
  "summary": "Explanation of completion"
}}
Respond ONLY with this valid JSON object."""

        messages = [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=f"Execute step '{step.name}': {step.description}")
        ]

        try:
            req = ChatRequest(
                model=task.selected_model or "nullpk",
                messages=messages,
                temperature=0.2,
                stream=False
            )
            resp = await self.provider.chat(req)

            # Parse tool proposals
            tool_calls = self._extract_tool_proposals(resp.content)
            
            # Execute tools through dispatcher
            for call in tool_calls:
                tool_name = call.get("tool_name")
                args = call.get("arguments", {})
                
                invocation = ToolInvocation(
                    tool_name=tool_name,
                    arguments=args,
                    task_id=task.id,
                    step_id=step.id
                )
                step.tool_invocations.append(invocation)

                try:
                    result = await tool_dispatcher.dispatch(
                        invocation=invocation,
                        policy=task.policy,
                        workspace_root=task.workspace_root
                    )
                    step.tool_results.append(result)
                except ApprovalRequiredException as appr_err:
                    # Suspend step and request approval
                    step.status = TaskStepStatus.WAITING_APPROVAL
                    appr_req = ApprovalRequest(
                        task_id=task.id,
                        step_id=step.id,
                        tool_invocation=invocation,
                        permission_tier=appr_err.tool_def.permission_tier,
                        description=f"Action '{tool_name}' requires approval: {args}"
                    )
                    task.pending_approvals.append(appr_req)
                    task.status = TaskStatus.WAITING_FOR_APPROVAL
                    return step

            # Step 3: Run Verification
            v_results = outcome_verifier.verify_step(step, workspace_root=task.workspace_root)
            step.verification_results = v_results
            
            # If any verification failed
            failed_verifications = [v for v in v_results if not v.passed]
            if failed_verifications:
                step.status = TaskStepStatus.FAILED
                step.error = f"Verification failed: {failed_verifications[0].evidence}"
            else:
                step.status = TaskStepStatus.COMPLETED
                step.completed_at = time.time()

        except Exception as e:
            step.status = TaskStepStatus.FAILED
            step.error = str(e)
            logger.error(f"Error executing step {step.name}: {e}", exc_info=True)

        return step

    def _extract_tool_proposals(self, content: str) -> List[Dict[str, Any]]:
        text = content.strip()
        if text.startswith("```json"):
            text = text[7:-3].strip()
        elif text.startswith("```"):
            text = text[3:-3].strip()

        # Try direct JSON parse
        try:
            data = json.loads(text)
            if isinstance(data, dict) and "tool_calls" in data:
                return data["tool_calls"]
        except Exception:
            pass

        # Search for embedded JSON
        match = re.search(r"\{.*\"tool_calls\".*\}", text, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
                return data.get("tool_calls", [])
            except Exception:
                pass

        return []
