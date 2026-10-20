import logging
import re
from typing import Dict, Any, Optional
from nexus_ai.forge.skill_compiler import CompiledSkill, SkillRegistry, skill_registry
from nexus_ai.tools.dispatcher import ToolDispatcher
from nexus_ai.tools.dispatcher import ApprovalRequiredException
from nexus_ai.tools.schemas import ToolInvocation
from nexus_ai.agent.verifier import outcome_verifier
from nexus_ai.security.policy import ExecutionPolicy

logger = logging.getLogger("nexus.forge.skill_executor")


def resolve_template(value, arguments):
    if isinstance(value, dict):
        return {key:resolve_template(item, arguments) for key,item in value.items()}
    if isinstance(value, list):
        return [resolve_template(item, arguments) for item in value]
    if isinstance(value, str):
        pattern = r'\{\{\s*([A-Za-z0-9_]+)\s*\}\}'
        match = re.fullmatch(pattern, value)
        if match:
            return arguments[match.group(1)]
        return re.sub(pattern, lambda match:str(arguments[match.group(1)]), value)
    return value

class SkillExecutionResult:
    def __init__(self, skill_id: str, success: bool, steps_executed: int, output: Any, error: Optional[str] = None):
        self.skill_id = skill_id
        self.success = success
        self.steps_executed = steps_executed
        self.output = output
        self.error = error

class SkillExecutor:
    """
    Executes compiled skills with caller-provided variable parameters.
    Substitutes parameters into templates, runs tools via ToolDispatcher,
    and independently verifies the results.
    """
    def __init__(self, registry: SkillRegistry = skill_registry):
        self.registry = registry
        self.dispatcher = ToolDispatcher()

    async def execute_skill(
        self,
        skill_id: str,
        user_arguments: Dict[str, Any],
        workspace_root: Optional[str] = None
    ) -> SkillExecutionResult:
        skill = self.registry.get_skill(skill_id)
        if not skill:
            return SkillExecutionResult(skill_id, False, 0, None, f"Skill '{skill_id}' not found.")

        from nexus_ai.forge.skill_compiler import SkillStatus
        if skill.status != SkillStatus.ACTIVE:
            return SkillExecutionResult(skill_id, False, 0, None, 'Enable this skill before executing it.')
        if skill.skill_type != 'workflow':
            return SkillExecutionResult(skill_id, False, 0, None, 'Instruction skills guide the agent; they are not executable workflows.')

        # 1. Validate provided arguments against skill parameter definitions
        merged_args = {}
        for pname, pdef in skill.inputs.items():
            if pname in user_arguments:
                val = user_arguments[pname]
                # Coerce types if needed
                if pdef.type == "number":
                    try:
                        val = float(val) if "." in str(val) else int(val)
                    except ValueError:
                        pass
                merged_args[pname] = val
            elif pdef.default is not None:
                merged_args[pname] = pdef.default
            elif pdef.required:
                return SkillExecutionResult(skill_id, False, 0, None, f"Missing required parameter '{pname}' for skill '{skill.name}'.")

        # 2. Execute steps sequentially with substituted parameters
        executed_steps = []
        policy = ExecutionPolicy()

        for step in skill.execution_steps:
            if self.registry.get_skill(skill_id).status != SkillStatus.ACTIVE:
                return SkillExecutionResult(skill_id, False, len(executed_steps), None, 'Skill was disabled during execution.')
            tool_name = step.get("tool")
            template_params = step.get("template_parameters", {})
            try:
                resolved_params = resolve_template(template_params, merged_args)
            except KeyError as exc:
                return SkillExecutionResult(skill_id, False, len(executed_steps), None, f'Missing template input: {exc}')

            if tool_name:
                inv = ToolInvocation(tool_name=tool_name, arguments=resolved_params, caller=f"skill_{skill_id}")
                try:
                    t_res = await self.dispatcher.dispatch(inv, policy=policy, workspace_root=workspace_root)
                except (ApprovalRequiredException, ValueError) as exc:
                    return SkillExecutionResult(skill_id, False, len(executed_steps), None, str(exc))
                step_record = {
                    "action": step.get("action"),
                    "tool": tool_name,
                    "parameters": resolved_params,
                    "output": t_res.output if t_res.success else t_res.error,
                    "success": t_res.success
                }
                executed_steps.append(step_record)
                if not t_res.success:
                    current = self.registry.get_skill(skill_id)
                    current.usage_count += 1
                    self.registry.save_skill(current)
                    return SkillExecutionResult(
                        skill_id, False, len(executed_steps), step_record["output"],
                        f"Step '{step.get('action')}' failed during tool invocation: {t_res.error}"
                    )

        # 3. Verify final outcome
        v_check = outcome_verifier.verify_trajectory_steps(executed_steps, workspace_root=workspace_root)
        success = v_check.get("verified", False)

        current = self.registry.get_skill(skill_id)
        current.usage_count += 1
        if success:
            current.success_count += 1
        self.registry.save_skill(current)

        return SkillExecutionResult(
            skill_id=skill_id,
            success=success,
            steps_executed=len(executed_steps),
            output=executed_steps[-1]["output"] if executed_steps else None,
            error=None if success else f"Verification failed: {v_check.get('evidence')}"
        )

# Global singleton executor
skill_executor = SkillExecutor()
