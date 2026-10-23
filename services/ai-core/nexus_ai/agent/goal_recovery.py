"""Checkpointed, bounded objective recovery above the ordinary tool/step loop."""
import hashlib
import json
import time

from nexus_ai.agent.models import TaskStatus, TaskStep, TaskStepStatus, Observation, VerificationRule
from nexus_ai.agent.recovery import recovery_manager, ErrorCategory


def progress_signature(task):
    # Repeated identical reads/launches do not create new progress merely because
    # their invocation IDs or timestamps differ. Teacher advice is not work done.
    rows = {json.dumps({'tool': o.tool_name, 'parameters': o.parameters, 'output': o.output},
                       sort_keys=True, default=str) for o in task.observations
            if o.success and o.tool_name not in ('discover_tools', 'teacher_guidance', 'goal_verification')}
    return hashlib.sha256('\n'.join(sorted(rows)).encode()).hexdigest()


async def continue_after_failure(context, task):
    if task.status != TaskStatus.FAILED or context._control_status is not None or task.continuation_stop_reason == 'user_rejected_action':
        return False
    reason = task.error or 'Outcome not verified.'
    if recovery_manager.categorize_error(reason) == ErrorCategory.PERMISSION_DENIED:
        return False
    elapsed = task.execution_elapsed_seconds
    if (task.iteration_count >= task.budget.max_iterations or
            task.tool_call_count >= task.budget.max_tool_calls or
            elapsed >= task.budget.max_time_seconds):
        task.error = reason + ' Automatic continuation stopped: task budget exhausted.'
        context.checkpoints.save_task(task)
        return False
    signature = progress_signature(task)
    stalled = sum(row.get('progress_signature') == signature for row in task.recovery_history)
    stop = ('recovery limit reached' if task.recovery_count >= task.budget.max_goal_recoveries else
            'repeated attempts produced no new observable progress' if stalled >= task.budget.max_stalled_recoveries else None)
    if stop:
        task.error = reason + ' Automatic continuation stopped: ' + stop + '.'
        context.checkpoints.save_task(task)
        await context._emit_event(task.id, 'goal_recovery_stopped', {'reason': stop})
        return False

    record = {'attempt': task.recovery_count + 1, 'reason': reason,
              'progress_signature': signature, 'started_at': time.time(), 'status': 'REPLANNING',
              'steps': [s.model_dump(mode='json') for s in task.steps]}
    task.recovery_count += 1
    task.recovery_history.append(record)
    task.status = TaskStatus.REPLANNING
    task.completed_at = None
    task.final_result = None
    task.observations.append(Observation(tool_name='goal_verification', success=False, error=reason))
    context._live_task = task
    context.checkpoints.save_task(task)
    await context._emit_event(task.id, 'task_replanning', {'reason': reason, 'recovery_attempt': task.recovery_count})

    failed_step = next((s for s in task.steps if s.status != TaskStepStatus.COMPLETED),
                       task.steps[-1] if task.steps else TaskStep(task_id=task.id, sequence_num=1,
                           name='Original objective', description=task.objective))
    # Use only the teacher already explicitly enabled for this task, at most once.
    if task.recovery_count > 1 and task.teacher_enabled and not task.teacher_consultations:
        await context.executor._consult_teacher(task, failed_step, reason)
    try:
        plan = await context.planner.replan(task, reason, failed_step)
        if context._control_status is not None:
            record['status'] = 'SUSPENDED'
            context.checkpoints.save_task(task)
            return False
        # Successful prefix remains in the active trajectory. Replaced failed
        # attempts remain in recovery_history, never relabeled as successful.
        prefix = []
        for step in task.steps:
            if step.status != TaskStepStatus.COMPLETED:
                break
            prefix.append(step)
        steps = list(prefix)
        for item in plan:
            steps.append(TaskStep(task_id=task.id, sequence_num=len(steps) + 1,
                name=item.get('step_name', 'Continue original objective'),
                description=item['description'], success_criteria=item.get('success_criteria', ''),
                verification_rules=context._declared_rules(item)))
        context._retain_objective_step(task, steps)
        if len(steps) > task.budget.max_steps:
            raise ValueError('Recovery plan exceeds task step budget.')
        # Carry caller-owned requirements into step feedback, not only the final
        # report. A model-generated plan cannot weaken those requirements.
        if task.file_outcome_contract is not None:
            for path, content in task.file_outcome_contract.expected_outputs.items():
                steps[-1].verification_rules.append(VerificationRule(rule_type='file_content_equals',
                    parameters={'path': path, 'content': content}, description='Caller-owned exact output requirement'))
        task.steps = steps
        task.current_step_index = len(prefix)
        context._retain_final_constraints(task)
        task.status = TaskStatus.READY
        task.error = None
        task.last_action_signature = None
        task.repeated_action_count = 0
        task.updated_at = time.time()
        record['status'] = 'RESUMED'
        context.checkpoints.save_task(task)
        context.checkpoints.create_checkpoint(task)
        return True
    except Exception as exc:
        record['status'] = 'FAILED'
        record['error'] = str(exc)
        task.status = context._control_status or TaskStatus.FAILED
        task.error = reason + ' Recovery planning failed: ' + str(exc)
        task.completed_at = time.time() if task.status == TaskStatus.FAILED else None
        context.checkpoints.save_task(task)
        return False

    finally:
        task.execution_elapsed_seconds += time.time() - record['started_at']
        context.checkpoints.save_task(task)
