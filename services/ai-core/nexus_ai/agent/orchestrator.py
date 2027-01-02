import time
import asyncio
import logging
from typing import Optional, Dict, Any, List

from nexus_ai.agent.models import (
    Task, TaskStatus, TaskStep, TaskStepStatus,
    Checkpoint, AgentEvent, VerificationRule, Observation
)
from nexus_ai.agent.checkpoints import checkpoint_manager, CheckpointManager
from nexus_ai.agent.planner import TaskPlanner
from nexus_ai.agent.executor import StepExecutor
from nexus_ai.agent.recovery import recovery_manager, ErrorCategory
from nexus_ai.agent.verifier import outcome_verifier
from nexus_ai.agent.events import event_bus
from nexus_ai.tools.dispatcher import tool_dispatcher
from nexus_ai.providers.base import LLMProvider

logger = logging.getLogger("nexus.agent.orchestrator")

class AgentOrchestrator:
    def __init__(
        self,
        provider: LLMProvider,
        checkpoints: CheckpointManager = checkpoint_manager
    ):
        self.provider = provider
        self.checkpoints = checkpoints
        self.planner = TaskPlanner(provider)
        self.executor = StepExecutor(provider)
        from nexus_ai.agent.opencode_adapter import OpenCodeAdapter
        self.opencode_adapter = OpenCodeAdapter()
        self._running_tasks: Dict[str, asyncio.Task] = {}
        self._live_task: Optional[Task] = None
        self._control_status: Optional[TaskStatus] = None

    def _get_task(self, task_id: str):
        if self._live_task is not None and self._live_task.id == task_id:
            return self._live_task
        return self.checkpoints.get_task(task_id)

    @staticmethod
    def _declared_rules(item):
        allowed = {'file_exists', 'file_content_equals', 'file_contains', 'python_code_syntax', 'json_schema_valid'}
        rules = [VerificationRule.model_validate(rule) for rule in item.get('verification_rules', [])]
        if any(rule.rule_type not in allowed for rule in rules):
            raise ValueError('Plan contains an unsupported verification rule')
        return rules

    @staticmethod
    def _retain_final_constraints(task):
        for step in task.steps:
            for rule in step.verification_rules:
                if rule.rule_type == 'file_content_equals' and rule not in task.final_verification_rules:
                    task.final_verification_rules.append(rule)

    @staticmethod
    def _retain_objective_step(task, steps):
        if any(step.name == "Fulfill and inspect requested outcome" for step in steps):
            return
        # If any step has explicit non-tool-execution verification rules (like file_exists, etc.), it already has specific outcome verifications.
        if any(rule.rule_type != "tool_execution_status" for step in steps for rule in step.verification_rules):
            return
        # If a step explicitly claims execution/implementation/testing of the objective, don't append a redundant synthetic step.
        execution_verbs = ("implement", "execute", "create", "write", "build", "generate", "test")
        has_execution_step = any(
            any(verb in step.name.lower() or verb in step.description.lower() for verb in execution_verbs)
            for step in steps
        )
        if has_execution_step:
            return

        steps.append(TaskStep(task_id=task.id, sequence_num=len(steps) + 1,
            name='Fulfill and inspect requested outcome',
            description=('Complete the original user request: ' + task.objective +
                '. Inspect actual current state through connected tools, perform remaining work, and inspect the resulting artifact. '
                'Setup alone does not fulfill the request. Ask for essential missing information or report a blocker; never substitute a tutorial.'),
            success_criteria=task.objective))

    async def create_task(
        self,
        objective: str,
        workspace_root: Optional[str] = None,
        model: str = "nullpk-3b",
        mode: str = "SUPERVISED",
        conversation_id: Optional[str] = None,
        agent_engine: Optional[str] = None
    ) -> Task:
        from nexus_ai.security.policy import AgentExecutionMode, SecurityPolicy, ActionTier
        from nexus_ai.agent.models import AgentEngine
        mode_norm = (mode or "supervised").lower()
        exec_mode = AgentExecutionMode(mode_norm) if mode_norm in AgentExecutionMode._value2member_map_ else AgentExecutionMode.SUPERVISED
        
        parsed_engine = AgentEngine.OPENCODE if (agent_engine or "").lower() == "opencode" else AgentEngine.NATIVE
        auto_tiers = (
            [ActionTier.READ_ONLY, ActionTier.LOW_RISK_WRITE, ActionTier.SENSITIVE]
            if exec_mode in (AgentExecutionMode.AUTONOMOUS_SCOPED, AgentExecutionMode.TRAINING_OBSERVATION)
            else [ActionTier.READ_ONLY, ActionTier.LOW_RISK_WRITE]
        )
        task_policy = SecurityPolicy(
            allowed_workspaces=[workspace_root] if workspace_root else None,
            auto_approve_tiers=auto_tiers,
        )
        task = Task(
            objective=objective,
            workspace_root=workspace_root,
            selected_model=model,
            mode=exec_mode,
            policy=task_policy,
            status=TaskStatus.CREATED,
            conversation_id=conversation_id,
            agent_engine=parsed_engine
        )
        self.checkpoints.save_task(task)
        await self._emit_event(task.id, "task_created", {
            "objective": objective,
            "workspace_root": workspace_root,
            "conversation_id": conversation_id,
            "mode": mode
        })
        return task

    async def plan_task(self, task_id: str) -> Task:
        task = self._get_task(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")

        task.status = TaskStatus.PLANNING
        task.updated_at = time.time()
        self.checkpoints.save_task(task)
        await self._emit_event(task.id, "status_changed", {"status": task.status.value})

        # Generate plan steps
        from nexus_ai.tools.registry import tool_registry
        tools_summary = tool_registry.catalog(task.objective)
        raw_plan = await self.planner.create_plan(task.objective, tools_summary=tools_summary)

        steps = []
        for idx, item in enumerate(raw_plan):
            step_name = item.get("step_name", f"Step {idx+1}")
            desc = item.get("description", "")
            
            # Infer verification rules for file operations and tests
            rules = self._declared_rules(item)
            desc_lower = desc.lower()
            exp_artifacts = item.get("expected_artifacts", [])
            for art in exp_artifacts:
                rules.append(VerificationRule(
                    rule_type="file_exists",
                    parameters={"path": art, "min_bytes": 1},
                    description=f"Verify {art} exists and has content"
                ))

            # Check for file extension tokens (.py, .json, .txt, .md, .stl, .step) in step description or objective
            import re
            filenames = re.findall(r'\b[\w-]+\.(?:py|json|txt|md|stl|step|csv|yaml|yml)\b', f"{desc} {step_name} {task.objective}")
            for fname in set(filenames):
                if not any(r.rule_type == "file_exists" and r.parameters.get("path") == fname for r in rules):
                    rules.append(VerificationRule(
                        rule_type="file_exists",
                        parameters={"path": fname, "min_bytes": 1},
                        description=f"Verify {fname} exists and has content"
                    ))

            if "test" in desc_lower or "pytest" in desc_lower:
                rules.append(VerificationRule(
                    rule_type="tool_execution_status",
                    description="Ensure tests executed successfully"
                ))
            elif "file" in desc_lower or "create" in desc_lower or "write" in desc_lower:
                rules.append(VerificationRule(
                    rule_type="tool_execution_status",
                    description="Ensure file operation completed successfully"
                ))

            step = TaskStep(
                task_id=task.id,
                sequence_num=idx + 1,
                name=step_name,
                description=desc,
                success_criteria=item.get("success_criteria", ""),
                status=TaskStepStatus.PENDING,
                verification_rules=rules
            )
            steps.append(step)

        self._retain_objective_step(task, steps)
        task.steps = steps
        self._retain_final_constraints(task)
        task.status = self._control_status or TaskStatus.READY
        task.updated_at = time.time()
        self.checkpoints.save_task(task)
        self.checkpoints.create_checkpoint(task)
        await self._emit_event(task.id, "task_planned", {
            "steps_count": len(steps),
            "steps": [{"name": s.name, "description": s.description} for s in steps]
        })
        return task

    async def run_task(self, task_id: str) -> Task:
        started = time.time()
        try:
            return await self._run_task_pass(task_id)
        finally:
            task = self._get_task(task_id)
            if task is not None:
                task.execution_elapsed_seconds += time.time() - started
                self.checkpoints.save_task(task)

    async def _run_task_pass(self, task_id: str) -> Task:
        task = self._get_task(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        self._live_task = task

        if task.status in (TaskStatus.CREATED, TaskStatus.CLASSIFYING):
            task = await self.plan_task(task_id)
        self._live_task = task
        if self._control_status in (TaskStatus.PAUSED, TaskStatus.CANCELLED):
            task.status = self._control_status
            self.checkpoints.save_task(task)
            return task
        self._retain_final_constraints(task)

        task.status = TaskStatus.RUNNING
        task.updated_at = time.time()
        self.checkpoints.save_task(task)
        await self._emit_event(task.id, "status_changed", {"status": task.status.value})

        if task.execution_started_at is None:
            task.execution_started_at = time.time()
            self.checkpoints.save_task(task)
        start_wall_time = time.time()

        # Run step loop
        while task.current_step_index < len(task.steps):
            # Check for suspension / termination states
            if task.status in (TaskStatus.PAUSED, TaskStatus.CANCELLED, TaskStatus.WAITING_FOR_APPROVAL, TaskStatus.BLOCKED):
                break

            # Enforce wall clock time budget
            elapsed = task.execution_elapsed_seconds + time.time() - start_wall_time
            if elapsed > task.budget.max_time_seconds:
                task.status = TaskStatus.FAILED
                task.error = f"Task exceeded wall-clock limit ({task.budget.max_time_seconds}s)."
                self.checkpoints.save_task(task)
                await self._emit_event(task.id, "task_failed", {"error": task.error})
                return task

            current_step = task.steps[task.current_step_index]
            await self._emit_event(task.id, "step_started", {
                "step_id": current_step.id,
                "step_name": current_step.name,
                "sequence_num": current_step.sequence_num
            })

            # Execute step through continuous observation-action engine or OpenCode coding engine
            from nexus_ai.agent.models import AgentEngine
            if getattr(task, "agent_engine", AgentEngine.NATIVE) == AgentEngine.OPENCODE:
                executed_step = await self.opencode_adapter.execute_step(task, current_step)
            else:
                executed_step = await self.executor.execute_step(current_step, task)
            task.steps[task.current_step_index] = executed_step
            if task.status in (TaskStatus.PAUSED, TaskStatus.CANCELLED):
                self.checkpoints.save_task(task)
                self.checkpoints.create_checkpoint(task)
                return task

            # 1. Approval needed
            if task.status == TaskStatus.WAITING_FOR_APPROVAL:
                self.checkpoints.save_task(task)
                self.checkpoints.create_checkpoint(task)
                await self._emit_event(task.id, "approval_required", {
                    "approvals": [a.model_dump() if hasattr(a, 'model_dump') else a.dict() for a in task.pending_approvals]
                })
                break

            # Route model-requested replanning through the same persisted goal
            # supervisor as verification failures. It must share the same limits.
            if getattr(executed_step, "_replan_requested", False):
                executed_step.status = TaskStepStatus.FAILED
                task.status = TaskStatus.FAILED
                task.error = 'Agent requested a changed plan: ' + str(getattr(
                    executed_step, '_replan_reason', 'Self-correction required'))
                self.checkpoints.save_task(task)
                return task

            # 3. Step failure & recovery
            if executed_step.status == TaskStepStatus.FAILED:
                should_retry, delay, category = recovery_manager.should_retry(executed_step, task)
                if should_retry:
                    task.status = TaskStatus.RETRYING
                    self.checkpoints.save_task(task)
                    await self._emit_event(task.id, "step_retrying", {
                        "step_id": executed_step.id,
                        "retry_count": executed_step.retry_count + 1,
                        "delay": delay,
                        "category": category.value
                    })
                    executed_step.retry_count += 1
                    await asyncio.sleep(min(delay, 2.0)) # bounded delay
                    continue
                else:
                    task.status = TaskStatus.FAILED
                    task.error = f"Step '{executed_step.name}' failed: {executed_step.error}"
                    task.completed_at = time.time()
                    self.checkpoints.save_task(task)
                    self.checkpoints.create_checkpoint(task)
                    await self._emit_event(task.id, "task_failed", {"error": task.error})
                    return task

            # 4. Step succeeded
            await self._emit_event(task.id, "step_completed", {
                "step_id": executed_step.id,
                "step_name": executed_step.name,
                "tools_used": [tr.tool_name for tr in executed_step.tool_results]
            })
            task.current_step_index += 1
            task.status = TaskStatus.RUNNING
            task.updated_at = time.time()
            self.checkpoints.save_task(task)
            self.checkpoints.create_checkpoint(task)

        # Check if all steps reached completion
        if task.current_step_index >= len(task.steps) and task.status in (TaskStatus.RUNNING, TaskStatus.EXECUTING_TOOL):
            task.status = TaskStatus.VERIFYING
            task.updated_at = time.time()
            self.checkpoints.save_task(task)
            await self._emit_event(task.id, "status_changed", {"status": task.status.value})

            # Real final verification: verify all step tool outcomes and artifacts
            all_step_dicts = []
            for s in task.steps:
                by_id = {inv.id: inv for inv in s.tool_invocations}
                for tr in s.tool_results:
                    inv_args = None
                    if tr.invocation_id in by_id:
                        inv_args = by_id[tr.invocation_id].arguments
                    all_step_dicts.append({
                        "action": s.name,
                        "tool": tr.tool_name,
                        "parameters": inv_args,
                        "output": tr.output if tr.success else tr.error,
                        "success": tr.success,
                        "error_code": tr.error_code
                    })

            from nexus_ai.agent.verifier import outcome_verifier, VerificationStatus
            v_report = outcome_verifier.verify_trajectory_steps(all_step_dicts, workspace_root=task.workspace_root)
            final_failures = [v.evidence for s in task.steps for v in outcome_verifier.verify_step(s, task.workspace_root) if not v.passed]
            final_failures.extend(v.evidence for rule in task.final_verification_rules
                                  if not (v := outcome_verifier._check_rule(rule, task.workspace_root)).passed)
            if final_failures:
                v_report = {'verified': False, 'status': VerificationStatus.VERIFIED_FAILURE,
                            'evidence': '; '.join(final_failures)}

            if task.file_outcome_contract is not None:
                import json
                from nexus_ai.agent.file_contracts import check_file_contract
                task.file_outcome_result = check_file_contract(task.file_outcome_contract, task.workspace_root)
                contract_evidence = json.dumps({'source': 'caller_file_contract', **task.file_outcome_result}, sort_keys=True)
                if not task.file_outcome_result['passed']:
                    v_report = {'verified': False, 'status': VerificationStatus.VERIFIED_FAILURE,
                                'evidence': contract_evidence}
                else:
                    v_report['evidence'] = str(v_report.get('evidence', '')) + '\n' + contract_evidence

            v_status = v_report.get("status")
            v_evidence = v_report.get("evidence", "")

            # A task must not become COMPLETED unless its declared final criteria have been verified.
            is_verified = (
                v_status == VerificationStatus.VERIFIED_SUCCESS and
                v_report.get("verified", False) and
                all(s.status == TaskStepStatus.COMPLETED for s in task.steps)
            )

            if is_verified:
                task.status = TaskStatus.COMPLETED
                task.completed_at = time.time()
                task.final_result = f"Task verified successfully.\n\nEvidence: {v_evidence}"
                await self._emit_event(task.id, "task_completed", {
                    "evidence": v_evidence,
                    "final_result": task.final_result
                })

                # Capture verified trajectory to The Forge for distillation
                try:
                    from nexus_ai.forge.trajectories import trajectory_recorder
                    trajectory_recorder.record_trajectory(
                        objective=task.objective,
                        model_identity=task.selected_model or "default",
                        steps=all_step_dicts,
                        task_id=task.id,
                        verification_passed=True,
                        provenance='teacher_assisted' if any(c.get('status') == 'ANSWERED' for c in task.teacher_consultations) else ('local' if task.selected_provider in ('nullpk', 'ollama') else 'cloud_model'),
                        consent_eligible=False,
                        training_approved=False,
                        outcome_evidence=v_evidence,
                        teacher_consultations=task.teacher_consultations
                    )
                except Exception as forge_err:
                    logger.warning(f"Forge trajectory capture notice: {forge_err}")

            elif v_status == VerificationStatus.INCONCLUSIVE:
                task.status = TaskStatus.INCONCLUSIVE
                task.error = f"Outcome inconclusive: {v_evidence}"
                task.completed_at = time.time()
                await self._emit_event(task.id, "task_inconclusive", {"evidence": v_evidence})
            elif v_status == VerificationStatus.AWAITING_USER_REVIEW:
                task.status = TaskStatus.AWAITING_USER_REVIEW
                task.error = f"Outcome requires user review: {v_evidence}"
                task.completed_at = time.time()
                await self._emit_event(task.id, "task_awaiting_review", {"evidence": v_evidence})
            else:
                if task.repair_attempts < task.max_repair_attempts:
                    task.repair_attempts += 1
                    logger.info(f"Task {task.id} failed verification ({v_evidence}). Triggering self-repair attempt {task.repair_attempts}/{task.max_repair_attempts}...")
                    repair_step = TaskStep(
                        task_id=task.id,
                        sequence_num=len(task.steps) + 1,
                        name=f"Self-Repair: Fix verification failure (Attempt {task.repair_attempts})",
                        description=f"Automated verification failed:\n{v_evidence}\n\nPlease inspect the code or test failures, resolve the defects, and ensure all tests and criteria pass.",
                        success_criteria="Verification tests and rules pass.",
                        status=TaskStepStatus.PENDING,
                        verification_rules=task.final_verification_rules.copy()
                    )
                    task.steps.append(repair_step)
                    task.status = TaskStatus.RUNNING
                    task.updated_at = time.time()
                    self.checkpoints.save_task(task)
                    self.checkpoints.create_checkpoint(task)
                    await self._emit_event(task.id, "self_repair_triggered", {
                        "attempt": task.repair_attempts,
                        "max_attempts": task.max_repair_attempts,
                        "evidence": v_evidence
                    })
                    return await self._run_task_pass(task_id)
                else:
                    task.status = TaskStatus.FAILED
                    task.error = f"Final outcome verification failed after {task.repair_attempts} self-repair attempts: {v_evidence}"
                    task.completed_at = time.time()
                    await self._emit_event(task.id, "task_failed", {"error": task.error})

            task.updated_at = time.time()
            self.checkpoints.save_task(task)
            self.checkpoints.create_checkpoint(task)

        return task

    async def approve_and_resume(self, task_id: str, approval_id: str, approved: bool) -> Task:
        task = self._get_task(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")

        matching = [a for a in task.pending_approvals if a.id == approval_id]
        if not matching:
            return task
        
        req = matching[0]
        req.status = "APPROVED" if approved else "REJECTED"
        req.resolved_at = time.time()
        self.checkpoints.save_approval(req)

        # Remove from pending
        task.pending_approvals = [a for a in task.pending_approvals if a.id != req.id]

        if not approved:
            task.continuation_stop_reason = 'user_rejected_action'
            task.status = TaskStatus.FAILED
            task.error = f"Action '{req.tool_invocation.tool_name}' was rejected by user."
            self.checkpoints.save_task(task)
            await self._emit_event(task.id, "task_failed", {"error": task.error})
            return task

        # If approved, dispatch the tool with is_pre_approved=True
        tool_res = await tool_dispatcher.dispatch(
            invocation=req.tool_invocation,
            policy=task.policy,
            workspace_root=task.workspace_root,
            is_pre_approved=True
        )

        if task.current_step_index < len(task.steps):
            current_step = task.steps[task.current_step_index]
            current_step.tool_results.append(tool_res)

            task.observations.append(Observation(step_id=current_step.id, tool_name=tool_res.tool_name,
                parameters=req.tool_invocation.arguments, success=tool_res.success,
                output=tool_res.output, error=tool_res.error))
            if req.tool_invocation.id not in {inv.id for inv in current_step.tool_invocations}:
                current_step.tool_invocations.append(req.tool_invocation)
            if tool_res.success:
                # Approval authorizes one call, not completion of the entire step.
                current_step.status = TaskStepStatus.PENDING
                task.status = TaskStatus.RUNNING
            else:
                current_step.status = TaskStepStatus.FAILED
                current_step.error = tool_res.error
                task.status = TaskStatus.FAILED
                task.error = f"Step '{current_step.name}' failed: {tool_res.error}"
                self.checkpoints.save_task(task)
                await self._emit_event(task.id, "task_failed", {"error": task.error})
                return task

        self.checkpoints.save_task(task)
        # Resume continuous task execution
        return await self.run_task(task.id)

    async def resume_task(self, task_id: str) -> Task:
        task = self._get_task(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")

        self._control_status = None
        if task.status not in (TaskStatus.CREATED, TaskStatus.PLANNING) and task.steps:
            task.status = TaskStatus.RUNNING
        else:
            task.status = TaskStatus.CREATED
        task.updated_at = time.time()
        self.checkpoints.save_task(task)
        await self._emit_event(task.id, "task_resumed", {"task_id": task_id})
        return await self.run_task(task_id)

    async def pause_task(self, task_id: str) -> Task:
        task = self._get_task(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        if task.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.FAILED):
            return task
        self._control_status = task.status = TaskStatus.PAUSED
        task.updated_at = time.time()
        self.checkpoints.save_task(task)
        await self._emit_event(task.id, "task_paused", {"task_id": task_id})
        return task

    async def cancel_task(self, task_id: str) -> Task:
        task = self._get_task(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        if task.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.FAILED):
            return task
        self._control_status = task.status = TaskStatus.CANCELLED
        task.updated_at = time.time()
        from nexus_ai.agent.models import AgentEngine
        if getattr(task, "agent_engine", AgentEngine.NATIVE) == AgentEngine.OPENCODE and task.engine_session_id:
            try:
                await self.opencode_adapter.cancel(task.engine_session_id)
            except Exception as e:
                logger.warning(f"Notice: Failed to abort OpenCode session {task.engine_session_id}: {e}")
        self.checkpoints.save_task(task)
        await self._emit_event(task.id, "task_cancelled", {"task_id": task_id})
        return task

    async def _emit_event(self, task_id: str, event_type: str, payload: Dict[str, Any]):
        evt = AgentEvent(task_id=task_id, event_type=event_type, payload=payload)
        self.checkpoints.record_event(evt)
        await event_bus.publish(evt)
