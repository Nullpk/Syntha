import json
import logging
from typing import List, Dict, Any, Optional
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatMessage
from nexus_ai.agent.models import Task, TaskStep

logger = logging.getLogger("nexus.agent.planner")

class TaskPlanner:
    def __init__(self, provider: LLMProvider):
        self.provider = provider

    async def create_plan(self, objective: str, tools_summary: str = "") -> List[Dict[str, Any]]:
        system_prompt = f"""You are an expert AI Autonomous Task Planner.
Break down the user's objective into a minimal, logical, dependency-ordered sequence of concrete, verifiable steps.
Use one step for a simple file creation. Do not invent input files, variables to discover, or unrelated prerequisites.
Available Tools:
{tools_summary or "File tools, Shell commands, MCP tools, Computer automation"}

Output STRICTLY a JSON array of objects with these keys:
- "step_name": Concise name of the step
- "description": Concrete instructions on what to inspect, execute, or produce
- "required_tools": List of tool names likely needed (e.g. ["write_file", "execute_command"])
- "expected_artifacts": List of expected files/outputs (e.g. ["calculator.py"])
- "success_criteria": Verifiable condition for success
- "risk_level": "LOW", "MEDIUM", or "HIGH"
- "verification_rules": Optional list of observable checks. For an explicitly requested literal file value, use {{"rule_type":"file_content_equals","parameters":{{"path":"output path","content":"the requested literal content"}}}}. Other supported checks: file_exists, file_contains, python_code_syntax, json_schema_valid. Do not invent expected values.

Example:
[
  {{"step_name": "Inspect Code", "description": "Read source files and identify bug", "required_tools": ["read_file"], "expected_artifacts": [], "success_criteria": "Root cause identified", "risk_level": "LOW"}},
  {{"step_name": "Apply Fix", "description": "Write corrected implementation", "required_tools": ["write_file"], "expected_artifacts": ["main.py"], "success_criteria": "File saved without syntax error", "risk_level": "MEDIUM"}},
  {{"step_name": "Run Verification Tests", "description": "Execute test suite", "required_tools": ["execute_command"], "expected_artifacts": [], "success_criteria": "All unit tests pass", "risk_level": "LOW"}}
]
"""
        messages = [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=objective)
        ]
        
        request = ChatRequest(
            model="default",
            messages=messages,
            temperature=0.2,
            stream=False
        )
        
        response = await self.provider.chat(request)
        return self._parse_plan_json(response.content, fallback_objective=objective)

    async def replan(self, task: Task, reason: str, failed_step: Optional[TaskStep] = None) -> List[Dict[str, Any]]:
        """
        Dynamically adjusts remaining steps based on runtime observations or failures.
        """
        completed = [s.name for s in task.steps if s.sequence_num <= task.current_step_index]
        last_obs = [f"{o.tool_name}: {'Success' if o.success else 'Error - ' + str(o.error)}" for o in task.observations[-5:]]

        system_prompt = f"""You are an AI Autonomous Task Planner performing dynamic self-correction and replanning.
The original plan encountered a blocker or new evidence requiring plan adjustment.

Original Objective: {task.objective}
Steps Completed So Far: {completed}
Failure/Replan Trigger: {reason}
Recent Observations: {last_obs}

Generate an UPDATED sequence of remaining steps to bypass the obstacle and verify the final objective.
Output STRICTLY a JSON array of step objects with: step_name, description, required_tools, expected_artifacts, success_criteria, risk_level, verification_rules.
Retain the original objective's literal output constraints; creating a missing output is not a reason to invent a different task.
"""
        messages = [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=f"Replanning needed: {reason}")
        ]
        request = ChatRequest(model=task.selected_model or "default", messages=messages, temperature=0.2, stream=False)
        response = await self.provider.chat(request)
        return self._parse_plan_json(response.content, fallback_objective=f"Recover: {reason}")

    def _parse_plan_json(self, content: str, fallback_objective: str) -> List[Dict[str, Any]]:
        try:
            cleaned = content.strip()
            if cleaned.startswith("```json"):
                cleaned = cleaned[7:]
            elif cleaned.startswith("```"):
                cleaned = cleaned[3:]
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3]
            cleaned = cleaned.strip()

            # Try direct JSON parsing
            try:
                parsed = json.loads(cleaned)
                if isinstance(parsed, list) and len(parsed) > 0:
                    normalized = []
                    for idx, p in enumerate(parsed):
                        if isinstance(p, dict):
                            normalized.append({
                                "step_name": p.get("step_name") or f"Step {idx+1}",
                                "description": p.get("description") or "",
                                "required_tools": p.get("required_tools", []),
                                "expected_artifacts": p.get("expected_artifacts", []),
                                "success_criteria": p.get("success_criteria", "Successful tool execution"),
                                "risk_level": p.get("risk_level", "LOW"),
                                "verification_rules": p.get("verification_rules", [])
                            })
                    if normalized:
                        return normalized
            except Exception:
                pass

            # Fallback 1: Extract JSON array with regex
            import re
            match = re.search(r"\[[\s\S]*\]", cleaned)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                    if isinstance(parsed, list) and len(parsed) > 0:
                        normalized = []
                        for idx, p in enumerate(parsed):
                            if isinstance(p, dict):
                                normalized.append({
                                    "step_name": p.get("step_name") or f"Step {idx+1}",
                                    "description": p.get("description") or "",
                                    "required_tools": p.get("required_tools", []),
                                    "expected_artifacts": p.get("expected_artifacts", []),
                                    "success_criteria": p.get("success_criteria", "Successful tool execution"),
                                    "risk_level": p.get("risk_level", "LOW"),
                                    "verification_rules": p.get("verification_rules", [])
                                })
                        if normalized:
                            return normalized
                except Exception:
                    pass

            # Fallback 2: Extract numbered step items from markdown (e.g. 1. Step name: description)
            step_matches = re.findall(r"(?:^|\n)\s*(?:\d+[\.\)]|Step\s+\d+[:\.\)])\s*([^\n]+)", cleaned, re.IGNORECASE)
            if step_matches and len(step_matches) >= 2:
                extracted_steps = []
                for idx, s in enumerate(step_matches):
                    line = s.strip()
                    name = f"Step {idx+1}"
                    desc = line
                    if ":" in line:
                        parts = line.split(":", 1)
                        name = parts[0].strip() or f"Step {idx+1}"
                        desc = parts[1].strip() or line
                    elif " - " in line:
                        parts = line.split(" - ", 1)
                        name = parts[0].strip() or f"Step {idx+1}"
                        desc = parts[1].strip() or line
                    extracted_steps.append({
                        "step_name": name[:50],
                        "description": desc,
                        "required_tools": [],
                        "expected_artifacts": [],
                        "success_criteria": f"Step '{name}' completed successfully",
                        "risk_level": "LOW"
                    })
                if extracted_steps:
                    return extracted_steps

        except Exception as e:
            logger.warning(f"Plan JSON parsing fallback: {e}")

        return [{
            "step_name": "Execute Objective",
            "description": fallback_objective,
            "required_tools": [],
            "expected_artifacts": [],
            "success_criteria": "Objective fulfilled",
            "risk_level": "LOW"
        }]

