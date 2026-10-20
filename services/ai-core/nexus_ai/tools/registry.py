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
    execute_run_command,
    execute_open_app,
    execute_install_mcp_server,
    execute_mcp_status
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
        from nexus_ai.tools.builtin.web_search import get_web_search_definition, execute_web_search
        self.register(get_web_search_definition(), execute_web_search)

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
            elif tool_def.name == "open_app":
                self.register(tool_def, execute_open_app)
            elif tool_def.name == "install_mcp_server":
                self.register(tool_def, execute_install_mcp_server)
            elif tool_def.name == "mcp_status":
                self.register(tool_def, execute_mcp_status)

        # Browser tools
        for tool_def in get_browser_tools_definitions():
            if tool_def.name == "browse_page":
                self.register(tool_def, execute_browse_page)
            elif tool_def.name == "open_browser":
                self.register(tool_def, execute_open_browser)
            else:
                def _make_handler(name: str):
                    async def _b_handler(args: Dict[str, Any], ws: Optional[str] = None):
                        import nexus_ai.browser.browser_tools as bt
                        fn = getattr(bt, f"execute_{name}", None)
                        if fn:
                            return await fn(args, ws)
                        raise NotImplementedError(f"No execution handler for browser tool '{name}'")
                    return _b_handler
                self.register(tool_def, _make_handler(tool_def.name))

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
                orig_name = t.get("name")
                server_id = t.get("_server_id")
                if not orig_name or not server_id:
                    continue
                tool_name = f"mcp_{orig_name}"
                if tool_name not in self._tools:
                    from nexus_ai.tools.schemas import ToolParameter, ToolParameterType
                    tool_def = ToolDefinition(
                        name=tool_name,
                        description=f"[MCP: {server_id}] {t.get('description', orig_name)}",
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

                    def make_mcp_handler(sid: str, tname: str):
                        async def handler(args: Dict[str, Any], workspace: Optional[str] = None):
                            call_args = args.get("arguments", args)
                            if not isinstance(call_args, dict):
                                call_args = {}
                            return await mcp_manager.execute_tool(sid, tname, call_args)
                        return handler

                    self._tools[tool_name] = tool_def
                    self._handlers[tool_name] = make_mcp_handler(server_id, orig_name)
        except Exception as e:
            logger.warning(f"Error syncing MCP tools: {e}")

# Global singleton tool registry
tool_registry = ToolRegistry()
