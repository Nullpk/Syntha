import json
import re
import time
import logging
from typing import Dict, Any, List, Optional, Tuple

from nexus_ai.agent.models import (
    Task, TaskStep, TaskStepStatus, TaskStatus,
    ApprovalRequest, VerificationResult, AgentDecision,
    AgentDecisionType, Observation, AgentEvent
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
    """
    Continuous Agent Execution Engine.
    Executes an iterative OBSERVE -> DECIDE -> ACT -> VERIFY -> UPDATE loop
    until the step is verified completed, approval is required, replanning is triggered,
    or execution is legitimately blocked.
    """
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

        await event_bus.publish(AgentEvent(
            task_id=task.id,
            event_type="step_started",
            payload={"step_id": step.id, "step_name": step.name, "sequence_num": step.sequence_num}
        ))

        # Iterative execution loop within the step (up to max 10 inner rounds)
        max_step_rounds = 10
        step_round = 0
        step_observations: List[Dict[str, Any]] = []

        while step_round < max_step_rounds:
            step_round += 1
            task.iteration_count += 1

            # Check task global limits
            if task.iteration_count > task.budget.max_iterations:
                step.status = TaskStepStatus.FAILED
                step.error = f"Task exceeded maximum allowed iterations ({task.budget.max_iterations})."
                return step

            if task.tool_call_count > task.budget.max_tool_calls:
                step.status = TaskStepStatus.FAILED
                step.error = f"Task exceeded maximum allowed tool calls ({task.budget.max_tool_calls})."
                return step

            # Build model prompt incorporating prior observations
            decision = await self._decide_next_action(step, task, step_observations)

            await event_bus.publish(AgentEvent(
                task_id=task.id,
                event_type="model_decision",
                payload={
                    "step_id": step.id,
                    "round": step_round,
                    "decision_type": decision.type.value,
                    "reasoning": decision.reasoning or "",
                    "tool_calls_count": len(decision.tool_calls)
                }
            ))

            # 1. Action: BLOCKED
            if decision.type == AgentDecisionType.BLOCKED:
                step.status = TaskStepStatus.FAILED
                step.error = f"Agent blocked: {decision.blocked_reason or 'Unable to make progress.'}"
                return step

            # 2. Action: REPLAN
            if decision.type == AgentDecisionType.REPLAN:
                step.error = decision.replan_reason or "Dynamic replanning requested"
                # Signal orchestrator that replan is requested
                setattr(step, "_replan_requested", True)
                setattr(step, "_replan_reason", decision.replan_reason)
                return step

            # 3. Action: REQUEST_TEACHER
            if decision.type == AgentDecisionType.REQUEST_TEACHER:
                await event_bus.publish(AgentEvent(
                    task_id=task.id,
                    event_type="teacher_requested",
                    payload={"query": decision.teacher_request or step.name}
                ))
                from nexus_ai.agent.teacher_controller import teacher_controller, LearningState
                teacher_controller.record_state_transition(
                    task.id, LearningState.STUDENT_EXECUTING, LearningState.TEACHER_REQUESTED,
                    {"query": decision.teacher_request}
                )
                # Feed guidance back into observations
                step_observations.append({
                    "type": "teacher_consultation",
                    "request": decision.teacher_request,
                    "note": "Teacher consultation recorded. Continue with adjusted operations."
                })
                continue

            # 4. Action: TOOL_CALL or MULTI_TOOL_CALL
            if decision.type in (AgentDecisionType.TOOL_CALL, AgentDecisionType.MULTI_TOOL_CALL) and decision.tool_calls:
                task.status = TaskStatus.EXECUTING_TOOL

                all_tools_succeeded = True
                for tc in decision.tool_calls:
                    t_name = tc.get("tool_name") or tc.get("name")
                    t_args = tc.get("arguments") or tc.get("parameters") or tc.get("args") or {}

                    if not t_name:
                        continue

                    # Check for repeated identical actions to prevent infinite loops
                    action_sig = f"{t_name}:{json.dumps(t_args, sort_keys=True)}"
                    if task.last_action_signature == action_sig:
                        # If this exact tool action has already executed in this step and succeeded:
                        past_match = [tr for tr in step.tool_results if tr.tool_name == t_name and tr.success]
                        if past_match:
                            v_results = outcome_verifier.verify_step(step, workspace_root=task.workspace_root)
                            if all(v.passed for v in v_results):
                                step.verification_results = v_results
                                step.status = TaskStepStatus.COMPLETED
                                step.completed_at = time.time()
                                return step

                        task.repeated_action_count += 1
                        if task.repeated_action_count >= task.budget.max_repeated_actions:
                            v_results = outcome_verifier.verify_step(step, workspace_root=task.workspace_root)
                            if all(v.passed for v in v_results) and step.tool_results and all(tr.success for tr in step.tool_results):
                                step.verification_results = v_results
                                step.status = TaskStepStatus.COMPLETED
                                step.completed_at = time.time()
                                return step
                            step.status = TaskStepStatus.FAILED
                            step.error = f"Loop detected: tool '{t_name}' repeated {task.repeated_action_count} times with identical arguments without progress."
                            return step
                    else:
                        task.last_action_signature = action_sig
                        task.repeated_action_count = 1

                    task.tool_call_count += 1
                    invocation = ToolInvocation(
                        tool_name=t_name,
                        arguments=t_args,
                        task_id=task.id,
                        step_id=step.id
                    )
                    step.tool_invocations.append(invocation)

                    await event_bus.publish(AgentEvent(
                        task_id=task.id,
                        event_type="tool_started",
                        payload={"tool_name": t_name, "arguments": t_args, "step_id": step.id}
                    ))

                    start_time = time.time()
                    try:
                        result = await tool_dispatcher.dispatch(
                            invocation=invocation,
                            policy=task.policy,
                            workspace_root=task.workspace_root
                        )
                        dur_ms = (time.time() - start_time) * 1000
                        result.duration_ms = dur_ms
                        step.tool_results.append(result)

                        # Record normalized observation
                        obs = Observation(
                            step_id=step.id,
                            tool_name=t_name,
                            parameters=t_args,
                            output=result.output if result.success else None,
                            error=result.error if not result.success else None,
                            success=result.success,
                            duration_ms=dur_ms
                        )
                        task.observations.append(obs)
                        step_observations.append({
                            "tool_name": t_name,
                            "arguments": t_args,
                            "success": result.success,
                            "output": str(result.output)[:1200] if result.success else None,
                            "error": str(result.error) if not result.success else None
                        })

                        evt_type = "tool_completed" if result.success else "tool_failed"
                        await event_bus.publish(AgentEvent(
                            task_id=task.id,
                            event_type=evt_type,
                            payload={
                                "tool_name": t_name,
                                "success": result.success,
                                "output": str(result.output)[:500] if result.success else str(result.error),
                                "duration_ms": round(dur_ms, 1),
                                "step_id": step.id
                            }
                        ))

                        if not result.success:
                            all_tools_succeeded = False

                    except ApprovalRequiredException as appr_err:
                        # Suspend step and request approval
                        step.status = TaskStepStatus.WAITING_APPROVAL
                        appr_req = ApprovalRequest(
                            task_id=task.id,
                            step_id=step.id,
                            tool_invocation=invocation,
                            permission_tier=appr_err.tool_def.permission_tier,
                            description=f"Action '{t_name}' requires user authorization: {t_args}"
                        )
                        task.pending_approvals.append(appr_req)
                        task.status = TaskStatus.WAITING_FOR_APPROVAL
                        await event_bus.publish(AgentEvent(
                            task_id=task.id,
                            event_type="approval_required",
                            payload={
                                "approval_id": appr_req.id,
                                "tool_name": t_name,
                                "arguments": t_args,
                                "description": appr_req.description
                            }
                        ))
                        return step

                # Continue continuous loop to allow model to observe tool outcomes and decide next action
                continue

            # 5. Action: FINAL_ANSWER or CONTINUE with no pending tools -> Verify Step
            if decision.type in (AgentDecisionType.FINAL_ANSWER, AgentDecisionType.CONTINUE) or not decision.tool_calls:
                await event_bus.publish(AgentEvent(
                    task_id=task.id,
                    event_type="verification_started",
                    payload={"step_id": step.id, "step_name": step.name}
                ))

                v_results = outcome_verifier.verify_step(step, workspace_root=task.workspace_root)
                step.verification_results = v_results
                failed_verifications = [v for v in v_results if not v.passed]

                if failed_verifications:
                    # Verification failed: feed back the exact failure evidence to the model
                    v_err = failed_verifications[0].evidence
                    await event_bus.publish(AgentEvent(
                        task_id=task.id,
                        event_type="verification_completed",
                        payload={"step_id": step.id, "passed": False, "evidence": v_err}
                    ))

                    step_observations.append({
                        "type": "verification_failure",
                        "error": v_err,
                        "instruction": "Step verification failed. Please correct the issue using tools or replan."
                    })

                    # If this was the last round, fail the step
                    if step_round >= max_step_rounds:
                        step.status = TaskStepStatus.FAILED
                        step.error = f"Verification failed after {step_round} rounds: {v_err}"
                        return step
                    # Otherwise loop back to let model self-correct!
                    continue
                else:
                    # Verification passed!
                    await event_bus.publish(AgentEvent(
                        task_id=task.id,
                        event_type="verification_completed",
                        payload={"step_id": step.id, "passed": True, "evidence": "All step criteria verified."}
                    ))
                    step.status = TaskStepStatus.COMPLETED
                    step.completed_at = time.time()
                    return step

        # If loop reached max rounds without completion
        step.status = TaskStepStatus.FAILED
        step.error = f"Step '{step.name}' did not reach verified completion within {max_step_rounds} execution rounds."
        return step

    async def _decide_next_action(
        self,
        step: TaskStep,
        task: Task,
        step_observations: List[Dict[str, Any]]
    ) -> AgentDecision:
        """
        Builds the current observation state and prompts the model for a structured decision.
        """
        tools_list = tool_registry.list_tools()
        tools_desc = "\n".join([f"- {t.name}: {t.description} (args: {[p.name for p in t.parameters]})" for t in tools_list[:15]])

        # Format past observations
        obs_text = "No tools executed yet in this step."
        if step_observations:
            obs_lines = []
            for idx, o in enumerate(step_observations):
                if o.get("type") == "verification_failure":
                    obs_lines.append(f"Observation {idx+1} [VERIFICATION FAILURE]: {o.get('error')}")
                elif o.get("type") == "teacher_consultation":
                    obs_lines.append(f"Observation {idx+1} [TEACHER]: {o.get('note')}")
                else:
                    status = "SUCCESS" if o.get("success") else "FAILED"
                    out = o.get("output") or o.get("error") or ""
                    obs_lines.append(f"Observation {idx+1} [{status}] `{o.get('tool_name')}`: {out}")
            obs_text = "\n".join(obs_lines)

        system_prompt = f"""You are the Autonomous Execution Agent of Nexus AI OS.
Your overarching objective is: {task.objective}
Workspace: {task.workspace_root or 'Default'}

You are actively executing Step {step.sequence_num}: {step.name}
Description: {step.description}

Available System Tools:
{tools_desc}

OBSERVATIONS & RECENT RESULTS:
{obs_text}

DECISION PROTOCOL:
Analyze the step objective and recent observations. You must decide the NEXT ACTION to take.
Output STRICTLY a JSON object matching one of these decision formats:

1. To call one or more tools:
{{
  "type": "TOOL_CALL",
  "reasoning": "Explain why this tool is chosen based on past observations",
  "tool_calls": [
    {{
      "tool_name": "tool_name_here",
      "arguments": {{ "arg1": "value1" }}
    }}
  ]
}}

2. If all work for this step is finished and ready for verification:
{{
  "type": "FINAL_ANSWER",
  "reasoning": "Explain how the step requirements have been fulfilled",
  "proposed_result": "Summary of what was created or validated"
}}

3. If an unexpected blocker requires changing the plan:
{{
  "type": "REPLAN",
  "reasoning": "Reason the current plan cannot succeed",
  "replan_reason": "Specific diagnosis of what needs to change"
}}

4. If you need teacher guidance or assistance:
{{
  "type": "REQUEST_TEACHER",
  "reasoning": "Why teacher help is needed",
  "teacher_request": "Specific question or task for teacher"
}}

5. If progress is completely blocked:
{{
  "type": "BLOCKED",
  "reasoning": "Why no further action can be taken",
  "blocked_reason": "Explanation of blocker"
}}

Output ONLY the valid JSON object. No extra text or Markdown formatting outside the JSON."""

        messages = [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=f"Step: '{step.name}'. Observations: {len(step_observations)} available. Decide next action.")
        ]

        try:
            req = ChatRequest(
                model=task.selected_model or "nullpk",
                messages=messages,
                temperature=0.1,
                stream=False
            )
            resp = await self.provider.chat(req)
            return self._parse_decision_json(resp.content, step)
        except Exception as e:
            logger.error(f"Model decision error: {e}")
            return AgentDecision(
                type=AgentDecisionType.BLOCKED,
                reasoning=f"Model decision failed with error: {str(e)}",
                blocked_reason=str(e)
            )

    def _parse_decision_json(self, content: str, step: TaskStep) -> AgentDecision:
        text = content.strip()
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

        # Try to parse JSON
        parsed: Dict[str, Any] = {}
        try:
            parsed = json.loads(text)
        except Exception:
            # Fallback regex extraction of JSON object
            match = re.search(r"\{[\s\S]*\}", text)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                except Exception:
                    pass

        # 1. Standard structured decision
        dtype_str = parsed.get("type", "").upper()
        if dtype_str in AgentDecisionType._value2member_map_:
            dtype = AgentDecisionType(dtype_str)
            return AgentDecision(
                type=dtype,
                reasoning=parsed.get("reasoning"),
                tool_calls=parsed.get("tool_calls", []),
                replan_reason=parsed.get("replan_reason"),
                teacher_request=parsed.get("teacher_request"),
                proposed_result=parsed.get("proposed_result"),
                blocked_reason=parsed.get("blocked_reason")
            )

        # 2. Legacy fallback: format with "tool_calls" array
        if "tool_calls" in parsed:
            calls = parsed["tool_calls"]
            if calls and isinstance(calls, list):
                return AgentDecision(
                    type=AgentDecisionType.TOOL_CALL if len(calls) == 1 else AgentDecisionType.MULTI_TOOL_CALL,
                    reasoning=parsed.get("summary") or parsed.get("reasoning"),
                    tool_calls=calls
                )
            else:
                return AgentDecision(
                    type=AgentDecisionType.FINAL_ANSWER,
                    reasoning=parsed.get("summary") or "Step completed without further tools.",
                    proposed_result=parsed.get("summary")
                )

        # 3. Direct tool_name or action or tool snippet fallback
        t_name = parsed.get("tool_name") or parsed.get("tool") or parsed.get("action")
        if t_name and isinstance(t_name, str):
            t_args = parsed.get("arguments") or parsed.get("parameters") or parsed.get("args") or {}
            if not t_args:
                t_args = {k: v for k, v in parsed.items() if k not in ("tool_name", "tool", "action", "type", "reasoning")}
            return AgentDecision(
                type=AgentDecisionType.TOOL_CALL,
                tool_calls=[{"tool_name": t_name, "arguments": t_args}]
            )

        # 4. Regex extraction for tool invocation code like tool_name("arg")
        fn_match = re.search(r'\b(write_file|read_file|run_command|open_app|open_browser|browser_search|browser_navigate|browse_page|list_directory)\s*\(([\s\S]*?)\)', content)
        if fn_match:
            fn_name = fn_match.group(1)
            raw_args = fn_match.group(2).strip()
            args_dict = {}
            single_str_match = re.match(r'^["\'](.*?)["\']$', raw_args)
            if single_str_match:
                val = single_str_match.group(1)
                if fn_name == "open_app":
                    args_dict = {"app_name": val}
                elif fn_name in ("open_browser", "browser_navigate"):
                    args_dict = {"url": val}
                elif fn_name == "run_command":
                    args_dict = {"command": val}
                elif fn_name in ("read_file", "list_directory"):
                    args_dict = {"path": val}
            return AgentDecision(
                type=AgentDecisionType.TOOL_CALL,
                reasoning=f"Extracted tool call `{fn_name}` from model output.",
                tool_calls=[{"tool_name": fn_name, "arguments": args_dict}]
            )

        # 5. Default: assume final answer if text seems descriptive
        return AgentDecision(
            type=AgentDecisionType.FINAL_ANSWER,
            reasoning=content[:300],
            proposed_result=content[:500]
        )
