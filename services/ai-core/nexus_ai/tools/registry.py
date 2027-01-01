import asyncio
import logging
from typing import Dict, Any, List, Optional, Callable, Coroutine
from nexus_ai.tools.schemas import ToolDefinition, ToolInvocation, ToolResult
from nexus_ai.tools.builtin.file_tools import (
    get_file_tools_definitions,
    execute_read_file,
    execute_write_file,
    execute_list_directory,
    execute_file_exists,
    execute_patch_file,
    execute_execute_code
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
    execute_cad_freecad_script,
    execute_cad_blender_script,
    execute_cad_blender_render_preview
)

logger = logging.getLogger("nexus.tools.registry")

class ToolRegistry:
    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}
        self._handlers: Dict[str, Callable[[Dict[str, Any], Optional[str]], Coroutine[Any, Any, Any]]] = {}
        self._mcp_tool_names = set()
        self._register_builtins()
        from nexus_ai.tools.schemas import ToolParameter, ToolParameterType
        self.register(ToolDefinition(name='discover_tools',
            description='Load complete argument schemas for named tools from the connected tool catalog. Does not execute those tools.',
            parameters=[ToolParameter(name='names', type=ToolParameterType.ARRAY,
                description='Exact tool names from the catalog, at most eight.', required=True)],
            permission_tier='READ_ONLY'), self.discover_tools)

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
            elif tool_def.name == "patch_file":
                self.register(tool_def, execute_patch_file)
            elif tool_def.name == "execute_code":
                self.register(tool_def, execute_execute_code)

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
            elif tool_def.name == "cad_blender_script":
                self.register(tool_def, execute_cad_blender_script)
            elif tool_def.name == "cad_blender_render_preview":
                self.register(tool_def, execute_cad_blender_render_preview)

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

    def search_tools(self, query: str = "", limit: int = 15) -> List[ToolDefinition]:
        """Return the top-k most relevant tools for a query, preserving core system tools."""
        all_tools = self.list_tools()
        if len(all_tools) <= limit:
            return all_tools

        import re
        core_names = (
            "discover_tools",
            "read_file",
            "write_file",
            "patch_file",
            "file_exists",
            "list_directory",
            "execute_code",
            "run_command",
        )
        selected: List[ToolDefinition] = []
        seen = set()
        for cname in core_names:
            tool = self._tools.get(cname)
            if tool:
                selected.append(tool)
                seen.add(tool.name)

        words = set(re.findall(r"[a-z0-9]{3,}", (query or "").lower()))
        remaining = [t for t in all_tools if t.name not in seen]
        if words:
            remaining.sort(
                key=lambda tool: -len(
                    words
                    & set(
                        re.findall(
                            r"[a-z0-9]{3,}",
                            (
                                tool.name
                                + " "
                                + tool.description
                                + " "
                                + " ".join(p.name for p in tool.parameters)
                            )
                            .lower()
                            .replace("_", " "),
                        )
                    )
                )
            )
        for t in remaining:
            if len(selected) >= limit:
                break
            selected.append(t)
        return selected

    def get_openai_tool_schemas(self) -> List[Dict[str, Any]]:
        return [tool.to_openai_schema() for tool in self._tools.values()]

    async def discover_tools(self, args, workspace=None):
        raw_names = args.get('names')
        if raw_names is None:
            raw_names = args.get('tool_names') or args.get('tools')
        if isinstance(raw_names, str) and raw_names.strip():
            raw_names = [n.strip() for n in raw_names.split(',') if n.strip()]
        if raw_names is None or (isinstance(raw_names, list) and len(raw_names) == 0):
            # Gracefully return top relevant tools instead of trapping local models in retry loops
            query = str(args.get('query') or '')
            return {'tools': [t.to_openai_schema() for t in self.search_tools(query, limit=8)]}
        if not isinstance(raw_names, list) or len(raw_names) > 8 or any(not isinstance(n, str) for n in raw_names):
            raise ValueError('Supply between one and eight exact tool names.')

        resolved = []
        missing = []
        for name in dict.fromkeys(raw_names):
            if name in self._tools:
                resolved.append(self._tools[name])
                continue
            # Allow short MCP tool names like 'execute_blender_code' -> 'mcp_blender_<hash>_execute_blender_code'
            suffix_matches = [t for k, t in self._tools.items() if k.endswith(f'_{name}')]
            if len(suffix_matches) == 1:
                resolved.append(suffix_matches[0])
            else:
                missing.append(name)
        if missing:
            raise ValueError('Tools unavailable: ' + ', '.join(missing))
        return {'tools': [t.to_openai_schema() for t in resolved]}

    def catalog(self, objective="", limit: int = 24):
        tools = self.search_tools(objective, limit=limit)
        return '\n'.join(f'{tool.name}: {tool.description[:140]}' for tool in tools)

    def sync_mcp_tools(self, mcp_manager: Any):
        """Refresh connected tools, preserving namespaced identity and argument schemas."""
        import re
        import hashlib
        from nexus_ai.tools.schemas import ToolParameter, ToolParameterType
        current = set()
        for tool in mcp_manager.get_all_tools():
            original, server = tool.get('name'), tool.get('_server_id')
            if not original or not server:
                continue
            prefix = re.sub(r'[^a-zA-Z0-9_]', '_', server)
            # Include a stable server fingerprint to avoid sanitized-name collisions.
            name = f'mcp_{prefix}_{hashlib.sha256(server.encode()).hexdigest()[:6]}_{original}'
            current.add(name)
            schema = tool.get('inputSchema') or {'type':'object','properties':{}}
            definition = ToolDefinition(name=name,
                description=f'[MCP: {server}] {tool.get("description", original)}',
                permission_tier='SENSITIVE', required_permissions=['mcp.execute'],
                parameters=[ToolParameter(name='arguments', type=ToolParameterType.OBJECT,
                    description='Arguments matching the discovered MCP schema.', required=True)],
                input_schema={'type':'object','properties':{'arguments':schema},'required':['arguments'],
                              'additionalProperties':False})
            def make_handler(server_id, tool_name):
                async def handler(args, workspace=None):
                    return await mcp_manager.execute_tool(server_id, tool_name, args['arguments'])
                return handler
            self.register(definition, make_handler(server, original))
        for stale in self._mcp_tool_names - current:
            self.unregister(stale)
        self._mcp_tool_names = current

# Global singleton tool registry
tool_registry = ToolRegistry()
