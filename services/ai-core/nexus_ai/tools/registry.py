import asyncio
import logging
from typing import Dict, Any, List, Optional, Callable, Coroutine
from nexus_ai.tools.schemas import ToolDefinition, ToolInvocation, ToolResult
from nexus_ai.tools.builtin.file_tools import (
    get_file_tools_definitions,
    execute_read_file,
    execute_write_file,
    execute_list_directory,
    execute_file_exists
)
from nexus_ai.tools.builtin.system_tools import (
    get_system_tools_definitions,
    execute_run_command
)
from nexus_ai.tools.builtin.browser_tools import (
    get_browser_tools_definitions,
    execute_browse_page,
    execute_open_browser
)
from nexus_ai.tools.builtin.cad_tools import (
    get_cad_tools_definitions,
    execute_cad_inspect_stl,
    execute_cad_fusion360_bridge,
    execute_cad_freecad_script
)

logger = logging.getLogger("nexus.tools.registry")

class ToolRegistry:
    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}
        self._handlers: Dict[str, Callable[[Dict[str, Any], Optional[str]], Coroutine[Any, Any, Any]]] = {}
        self._register_builtins()

    def _register_builtins(self):
        # File tools
        for tool_def in get_file_tools_definitions():
            if tool_def.name == "read_file":
                self.register(tool_def, execute_read_file)
            elif tool_def.name == "write_file":
                self.register(tool_def, execute_write_file)
            elif tool_def.name == "list_directory":
                self.register(tool_def, execute_list_directory)
            elif tool_def.name == "file_exists":
                self.register(tool_def, execute_file_exists)

        # System tools
        for tool_def in get_system_tools_definitions():
            if tool_def.name == "run_command":
                self.register(tool_def, execute_run_command)

        # Browser tools
        for tool_def in get_browser_tools_definitions():
            if tool_def.name == "browse_page":
                self.register(tool_def, execute_browse_page)
            elif tool_def.name == "open_browser":
                self.register(tool_def, execute_open_browser)

        # CAD tools
        for tool_def in get_cad_tools_definitions():
            if tool_def.name == "cad_inspect_stl":
                self.register(tool_def, execute_cad_inspect_stl)
            elif tool_def.name == "cad_fusion360_bridge":
                self.register(tool_def, execute_cad_fusion360_bridge)
            elif tool_def.name == "cad_freecad_script":
                self.register(tool_def, execute_cad_freecad_script)

    def register(
        self,
        definition: ToolDefinition,
        handler: Callable[[Dict[str, Any], Optional[str]], Coroutine[Any, Any, Any]]
    ):
        self._tools[definition.name] = definition
        self._handlers[definition.name] = handler
        logger.debug(f"Registered tool: {definition.name} ({definition.permission_tier})")

    def unregister(self, name: str):
        self._tools.pop(name, None)
        self._handlers.pop(name, None)

    def get_tool(self, name: str) -> Optional[ToolDefinition]:
        return self._tools.get(name)

    def get_handler(self, name: str) -> Optional[Callable]:
        return self._handlers.get(name)

    def list_tools(self) -> List[ToolDefinition]:
        return list(self._tools.values())

    def get_openai_tool_schemas(self) -> List[Dict[str, Any]]:
        return [tool.to_openai_schema() for tool in self._tools.values()]

    def sync_mcp_tools(self, mcp_manager: Any):
        """Register dynamic tools discovered through MCP servers."""
        try:
            mcp_tools = mcp_manager.get_all_tools()
            for t in mcp_tools:
                tool_name = f"mcp_{t.get('name', 'tool')}"
                if tool_name not in self._tools:
                    # Create generic ToolDefinition for discovered MCP tool
                    from nexus_ai.tools.schemas import ToolParameter, ToolParameterType
                    tool_def = ToolDefinition(
                        name=tool_name,
                        description=t.get("description", "Discovered MCP tool"),
                        permission_tier="SENSITIVE",
                        required_permissions=["mcp.execute"],
                        parameters=[
                            ToolParameter(
                                name="arguments",
                                type=ToolParameterType.OBJECT,
                                description="Arguments for the MCP tool.",
                                required=False,
                                default={}
                            )
                        ]
                    )
                    
                    async def make_mcp_handler(orig_name=t.get("name")):
                        async def handler(args: Dict[str, Any], workspace: Optional[str] = None):
                            return await mcp_manager.call_tool(orig_name, args.get("arguments", args))
                        return handler

                    # Handled dynamically
                    self._tools[tool_name] = tool_def
        except Exception as e:
            logger.warning(f"Error syncing MCP tools: {e}")

# Global singleton tool registry
tool_registry = ToolRegistry()
