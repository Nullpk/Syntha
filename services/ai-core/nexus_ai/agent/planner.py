import json
import logging
import re
from typing import List, Dict, Any, Optional
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatMessage
from nexus_ai.agent.models import Task, TaskStep, VerificationRule

logger = logging.getLogger("nexus.agent.planner")

SUPPORTED_RULES = ('file_exists', 'file_content_equals', 'file_contains', 'python_code_syntax', 'json_schema_valid')


def plan_response_format():
    """Constrain generation to checks the runtime can actually execute."""
    rule_variants = []
    for name in SUPPORTED_RULES:
        params = {'path': {'type': 'string', 'minLength': 1}}
        required = ['path']
        if name == 'file_content_equals':
            params['content'] = {'type': 'string'}
            required.append('content')
        elif name == 'file_contains':
            params['substring'] = {'type': 'string', 'minLength': 1}
            required.append('substring')
        elif name == 'file_exists':
            params['min_bytes'] = {'type': 'integer', 'minimum': 0}
        rule_variants.append({'type': 'object', 'properties': {
            'rule_type': {'const': name},
            'parameters': {'type': 'object', 'properties': params, 'required': required, 'additionalProperties': False},
            'description': {'type': 'string'}},
            'required': ['rule_type', 'parameters'], 'additionalProperties': False})
    properties = {
        'step_name': {'type': 'string', 'minLength': 1},
        'description': {'type': 'string', 'minLength': 1},
        'required_tools': {'type': 'array', 'items': {'type': 'string'}},
        'expected_artifacts': {'type': 'array', 'items': {'type': 'string'}},
        'success_criteria': {'type': 'string', 'minLength': 1},
        'risk_level': {'enum': ['LOW', 'MEDIUM', 'HIGH']},
        'verification_rules': {'type': 'array', 'items': {'anyOf': rule_variants}},
    }
    return {'type': 'json_object', 'schema': {'type': 'array', 'minItems': 1, 'maxItems': 8,
        'items': {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}}}


CHECK_GUIDANCE = """Verification rules are filesystem checks only. For connected applications, use an empty
verification_rules array and put concrete observable results in success_criteria; plan inspection using the
application's discovered MCP tools to verify those results. Never invent checks such as window_open.
expected_artifacts contains only actual filesystem paths to files the user requested, not object names or windows.
Discover available tool schemas before calling unfamiliar MCP tools. Preserve existing document geometry.
For missing essential dimensions or units, ask the user before creating geometry. Keep the plan concise.
"""


class PlanValidationError(ValueError):
    """A bounded model-plan repair failed, rather than a runtime programming error."""


class TaskPlanner:
    def __init__(self, provider: LLMProvider):
        self.provider = provider

    async def create_plan(self, objective: str, tools_summary: str = "") -> List[Dict[str, Any]]:
        # Put objective-relevant tools before unrelated catalog entries so bounded local
        # contexts retain the connected application rather than only generic tools.
        words = set(re.findall(r'[a-z0-9]{3,}', objective.lower()))
        lines = tools_summary.splitlines()
        lines.sort(key=lambda line: -len(words & set(re.findall(r'[a-z0-9]{3,}', line.lower().replace('_', ' ')))))
        tools_summary = '\n'.join(lines)
        system_prompt = """You are an expert AI Autonomous Task Planner.
Break down the user's objective into a minimal, dependency-ordered plan covering the complete requested result.
Opening an application alone never completes a request to create an object in it.
Never treat skills, workflows, or operational guidelines as desktop applications or executable programs; never call open_app for a skill or workflow.
Use only tool names from the available catalog. Discover unfamiliar MCP schemas before calling those tools.
When matching connected application tools exist, plan to use them directly; do not substitute tutorial searches.
Prefer connected application tools for application work. Inspect existing state, perform the requested work,
and inspect the result. Ask for essential missing information before irreversible work.
For simple file creation use one step. Never invent unrelated prerequisites or inputs.
For local file creation, reading, editing, or running Python/shell scripts, use write_file, read_file, patch_file, execute_code, or run_command directly—never use a web browser for local files.
Never add a discover_tools step for built-in tools (write_file, read_file, patch_file, file_exists, list_directory, execute_code, run_command). Only attach file_exists or file_content_equals verification_rules to the step that actually writes that file.
Return only a JSON array with step_name, description, required_tools, expected_artifacts,
success_criteria, risk_level (LOW/MEDIUM/HIGH), verification_rules.
Supported filesystem rule_type values: file_exists, file_content_equals, file_contains,
python_code_syntax, json_schema_valid. Each rule has parameters.path; file_content_equals also needs
parameters.content (exact requested literal); file_contains needs parameters.substring.
""" + CHECK_GUIDANCE + "\nAvailable Tools:\n" + (tools_summary or "Discover connected tools using discover_tools.")
        messages = [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=objective)
        ]
        
        request = ChatRequest(
            model="default",
            messages=messages,
            temperature=0.2,
            max_tokens=1536,
            metadata={"response_format": plan_response_format()},
            stream=False
        )
        
        return await self._validated_plan(request, objective)

    async def replan(self, task: Task, reason: str, failed_step: Optional[TaskStep] = None) -> List[Dict[str, Any]]:
        """
        Dynamically adjusts remaining steps based on runtime observations or failures.
        """
        completed = [s.name for s in task.steps if s.sequence_num <= task.current_step_index]
        last_obs = [{'tool': o.tool_name, 'success': o.success,
                     'output': str(o.output)[:1200], 'error': o.error} for o in task.observations[-5:]]
        from nexus_ai.tools.registry import tool_registry
        catalog = tool_registry.catalog(task.objective)

        system_prompt = f"""You are an AI Autonomous Task Planner performing dynamic self-correction and replanning.
The original plan encountered a blocker or new evidence requiring plan adjustment.

Original Objective: {task.objective}
Steps Completed So Far: {completed}
Failure/Replan Trigger: {reason}
Recent Observations: {last_obs}

Generate an UPDATED sequence of remaining steps to bypass the obstacle and verify the final objective.
Output STRICTLY a JSON array of step objects with: step_name, description, required_tools, expected_artifacts, success_criteria, risk_level, verification_rules.
Retain the original objective's literal output constraints; creating a missing output is not a reason to invent a different task.
Use the failure evidence to change the approach, not repeat the same unsupported action.
Available tool catalog (discover unfamiliar schemas first):
{catalog}
"""
        messages = [
            ChatMessage(role="system", content=system_prompt + "\n" + CHECK_GUIDANCE),
            ChatMessage(role="user", content=f"Replanning needed: {reason}")
        ]
        request = ChatRequest(model=task.selected_model or "default", messages=messages, temperature=0.2, max_tokens=1536, metadata={"response_format": plan_response_format()}, stream=False)
        return await self._validated_plan(request, task.objective)

    async def _validated_plan(self, request, objective):
        for attempt in range(2):
            response = await self.provider.chat(request)
            try:
                plan = self._parse_plan_json(response.content, fallback_objective=objective)
                for step in plan:
                    rules = step.get('verification_rules', [])
                    if not isinstance(rules, list):
                        raise ValueError('verification_rules must be an array.')
                    for raw_rule in rules:
                        rule = VerificationRule.model_validate(raw_rule)
                        if rule.rule_type not in SUPPORTED_RULES:
                            raise ValueError('Unsupported verification rule_type: ' + rule.rule_type)
                        params = rule.parameters
                        if not isinstance(params.get('path'), str) or not params['path'].strip():
                            raise ValueError('Filesystem verification requires a nonempty path.')
                        if rule.rule_type == 'file_content_equals' and not isinstance(params.get('content'), str):
                            raise ValueError('file_content_equals requires literal content.')
                        if rule.rule_type == 'file_contains' and (not isinstance(params.get('substring'), str) or not params['substring']):
                            raise ValueError('file_contains requires a nonempty substring.')

                return plan
            except (ValueError, TypeError) as exc:
                if attempt:
                    raise PlanValidationError('Planner returned invalid verification rules after one repair attempt.') from exc
                request = request.model_copy(update={'messages': request.messages + [
                    ChatMessage(role='assistant', content=response.content),
                    ChatMessage(role='user', content=(
                        f'The plan failed schema validation: {exc}. Return the full corrected JSON array. '
                        'Each verification rule must use rule_type, parameters (a JSON object), and optional description. '
                        'Supported rule_type values: file_exists, file_content_equals, file_contains, python_code_syntax, json_schema_valid. '
                        'For exact file contents use {"rule_type":"file_content_equals","parameters":{"path":"relative output path","content":"exact requested content"}}. '
                        + CHECK_GUIDANCE + 'Keep the original objective and literal values unchanged. Do not invent criteria.'))]})

    def _parse_plan_json(self, content: str, fallback_objective: str) -> List[Dict[str, Any]]:
        cleaned = content.strip()
        if cleaned.startswith('```'):
            cleaned = cleaned.split('\n', 1)[-1].rsplit('```', 1)[0].strip()
        parsed = json.loads(cleaned)
        if not isinstance(parsed, list) or not parsed or any(not isinstance(item, dict) for item in parsed):
            raise ValueError('Plan must be a nonempty JSON array of step objects.')
        for item in parsed:
            if not isinstance(item.get('description'), str) or not item['description'].strip():
                raise ValueError('Each step requires concrete instructions.')
            for key in ('required_tools', 'expected_artifacts'):
                if not isinstance(item.get(key, []), list) or any(not isinstance(x, str) for x in item.get(key, [])):
                    raise ValueError(key + ' must be an array of strings.')
        return parsed

