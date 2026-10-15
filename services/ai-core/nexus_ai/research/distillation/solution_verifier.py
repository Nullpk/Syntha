import ast
import json
import logging
from typing import Dict, Any, List, Optional
from nexus_ai.tools.registry import tool_registry

logger = logging.getLogger("nexus.research.distillation.verifier")

class SolutionVerifier:
    """
    Independently verifies teacher outputs before admitting them into
    distillation datasets.
    """
    def __init__(self, registry=None):
        self.tool_reg = registry or tool_registry

    def verify_tool_sequence(self, tool_calls: List[Dict[str, Any]]) -> tuple[bool, Optional[str]]:
        if not tool_calls:
            return False, "Tool sequence is empty"

        for call in tool_calls:
            tool_name = call.get("tool_name")
            if not tool_name:
                return False, "Missing tool_name in call structure"

            # Check if tool is registered
            registered = self.tool_reg.get_tool(tool_name)
            if not registered:
                # Check MCP registered tools
                if not (tool_name.startswith("mcp_") or tool_name in ["read_file", "write_file", "list_dir", "inspect_stl"]):
                    return False, f"Tool '{tool_name}' is not in the system ToolRegistry"

            params = call.get("parameters", {})
            if not isinstance(params, dict):
                return False, f"Parameters for tool '{tool_name}' must be a dictionary"

        return True, None

    def verify_code_solution(self, code_str: str) -> tuple[bool, Optional[str]]:
        if not code_str or not code_str.strip():
            return False, "Generated code solution is empty"

        try:
            ast.parse(code_str)
            return True, None
        except SyntaxError as e:
            return False, f"Code syntax error: {str(e)}"

solution_verifier = SolutionVerifier()
