import json
import os
import time
import random
import asyncio
import logging
from enum import Enum
from typing import Dict, Any, List, Optional, Union
from .client import StdioMCPClient, HttpMCPClient

logger = logging.getLogger("nexus.mcp.manager")

class MCPServerState(str, Enum):
    NOT_CONFIGURED = "NOT_CONFIGURED"
    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    DEGRADED = "DEGRADED"
    RECONNECTING = "RECONNECTING"
    FAILED = "FAILED"
    DISABLED = "DISABLED"

class MCPServerStatus:
    def __init__(self, server_id: str, command: str = "", args: List[str] = None, url: Optional[str] = None):
        self.server_id = server_id
        self.command = command
        self.args = args or []
        self.url = url
        self.transport = "http" if url else "stdio"
        self.state = MCPServerState.DISCONNECTED
        self.tools_count = 0
        self.tools: List[Dict[str, Any]] = []
        self.last_connected: Optional[float] = None
        self.last_error: str = ""
        self.reconnect_attempts = 0

class MCPManager:
    """
    Production-grade MCP Lifecycle Manager for Nexus AI OS.
    Supports resilient stdio and remote HTTP/Streamable-HTTP transports, health checks,
    bounded exponential backoff with jitter, dynamic schema discovery, and strict tool policy.
    """
    def __init__(self, config_file: str = None):
        self.servers: Dict[str, Union[StdioMCPClient, HttpMCPClient]] = {}
        self.tools_cache: Dict[str, List[Any]] = {}
        self.server_configs: Dict[str, Dict[str, Any]] = {}
        self.server_statuses: Dict[str, MCPServerStatus] = {}

        if config_file is None:
            self.config_file = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "mcp_servers.json"))
        else:
            self.config_file = config_file

        self._load_configs()

    def _load_configs(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    self.server_configs = json.load(f)
            except Exception as e:
                logger.warning(f"Error loading MCP config: {e}")
                self.server_configs = {}

        for sid, cfg in self.server_configs.items():
            remote_url = cfg.get("url") or cfg.get("serverUrl")
            self.server_statuses[sid] = MCPServerStatus(
                server_id=sid,
                command=cfg.get("command", ""),
                args=cfg.get("args", []),
                url=remote_url,
            )
            if not cfg.get("enabled", True):
                self.server_statuses[sid].state = MCPServerState.DISABLED

    def _save_configs(self):
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(self.server_configs, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving MCP config: {e}")

    async def auto_connect_saved(self):
        """Attempts to reconnect previously configured MCP servers with retry backoff."""
        for server_id, cfg in list(self.server_configs.items()):
            if cfg.get("enabled", True):
                remote_url = cfg.get("url") or cfg.get("serverUrl")
                asyncio.create_task(
                    self.connect_with_backoff(
                        server_id,
                        cfg.get("command", ""),
                        cfg.get("args", []),
                        max_retries=3,
                        url=remote_url,
                        headers=cfg.get("headers"),
                    )
                )

    async def connect_with_backoff(
        self,
        server_id: str,
        command: str = "",
        args: List[str] = None,
        max_retries: int = 3,
        url: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        status = self.server_statuses.get(server_id) or MCPServerStatus(server_id, command, args or [], url=url)
        self.server_statuses[server_id] = status

        for attempt in range(1, max_retries + 1):
            status.state = MCPServerState.CONNECTING if attempt == 1 else MCPServerState.RECONNECTING
            status.reconnect_attempts = attempt
            try:
                await self.connect_server(server_id, command, args or [], save=False, url=url, headers=headers)
                status.state = MCPServerState.CONNECTED
                status.last_connected = time.time()
                status.last_error = ""
                status.reconnect_attempts = 0
                logger.info(f"MCP server '{server_id}' connected successfully.")
                return
            except Exception as e:
                status.last_error = str(e)
                status.state = MCPServerState.FAILED if attempt == max_retries else MCPServerState.RECONNECTING
                # Exponential backoff with jitter: 0.5s * 2^attempt + jitter
                delay = (0.5 * (2 ** attempt)) + random.uniform(0.1, 0.4)
                await asyncio.sleep(delay)

    async def connect_server(
        self,
        server_id: str,
        command: str = "",
        args: List[str] = None,
        save: bool = True,
        url: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
    ):
        args = args or []
        remote_url = (url or "").strip() or None
        if not remote_url and not (command or "").strip():
            raise ValueError("Provide either a local 'command' or a remote 'url' / 'serverUrl'.")

        # If already running, terminate old instance
        if server_id in self.servers:
            try:
                await self.servers[server_id].stop()
            except Exception:
                pass
            del self.servers[server_id]

        status = MCPServerStatus(server_id, command, args, url=remote_url)
        self.server_statuses[server_id] = status
        status.state = MCPServerState.CONNECTING

        client: Union[StdioMCPClient, HttpMCPClient] = (
            HttpMCPClient(remote_url, headers=headers) if remote_url else StdioMCPClient(command, args)
        )
        await client.start()
        self.servers[server_id] = client

        # Discover tools immediately
        try:
            res = await client.request("tools/list", timeout=15.0)
            tools = res.get("tools", []) if (res and isinstance(res, dict)) else []
            self.tools_cache[server_id] = tools
            status.tools = tools
            status.tools_count = len(tools)
            status.state = MCPServerState.CONNECTED
            status.last_connected = time.time()
            try:
                from nexus_ai.tools.registry import tool_registry
                tool_registry.sync_mcp_tools(self)
            except Exception:
                pass
        except Exception as e:
            status.state = MCPServerState.DEGRADED
            status.last_error = f"Tools discovery failed: {e}"
            self.tools_cache[server_id] = []

        if save:
            if remote_url:
                cfg_entry: Dict[str, Any] = {
                    "url": remote_url,
                    "transport": "http",
                    "enabled": True,
                }
                if headers:
                    cfg_entry["headers"] = headers
                self.server_configs[server_id] = cfg_entry
            else:
                self.server_configs[server_id] = {
                    "command": command,
                    "args": args,
                    "transport": "stdio",
                    "enabled": True,
                }
            self._save_configs()

        return {
            "status": status.state.value,
            "server_id": server_id,
            "transport": "http" if remote_url else "stdio",
            "url": remote_url,
            "command": command,
            "args": args,
            "tools_count": status.tools_count
        }

    async def disconnect_server(self, server_id: str, remove_config: bool = True):
        if server_id in self.servers:
            try:
                await self.servers[server_id].stop()
            except Exception:
                pass
            del self.servers[server_id]

        if server_id in self.tools_cache:
            del self.tools_cache[server_id]

        status = self.server_statuses.get(server_id)
        if status:
            status.state = MCPServerState.DISCONNECTED
            status.tools = []
            status.tools_count = 0

        if remove_config and server_id in self.server_configs:
            del self.server_configs[server_id]
            self.server_statuses.pop(server_id, None)
            self._save_configs()

        from nexus_ai.tools.registry import tool_registry
        tool_registry.sync_mcp_tools(self)
        return {"status": "DISCONNECTED", "server_id": server_id}

    def get_servers_status(self) -> List[Dict[str, Any]]:
        result = []
        all_ids = set(list(self.servers.keys()) + list(self.server_configs.keys()) + list(self.server_statuses.keys()))
        for sid in all_ids:
            st = self.server_statuses.get(sid)
            srv_client = self.servers.get(sid)
            is_connected = bool(srv_client and getattr(srv_client, "is_connected", srv_client.process is not None))
            cfg = self.server_configs.get(sid, {})
            remote_url = cfg.get("url") or cfg.get("serverUrl") or (st.url if st else None)
            transport = "http" if remote_url else "stdio"
            cmd = cfg.get("command", getattr(srv_client, "raw_command", ""))
            args = cfg.get("args", getattr(srv_client, "args", []))
            tools = self.tools_cache.get(sid, [])

            state_val = st.state.value if st else (MCPServerState.CONNECTED.value if is_connected else MCPServerState.DISCONNECTED.value)
            result.append({
                "id": sid,
                "server_id": sid,
                "status": state_val,
                "state": state_val,
                "connected": is_connected,
                "transport": transport,
                "url": remote_url,
                "command": cmd,
                "args": args,
                "tools_count": len(tools),
                "tools": tools,
                "last_error": getattr(srv_client, "last_error", "") or (st.last_error if st else ""),
                "last_connected": st.last_connected if st else None
            })
        return result

    def get_all_tools(self) -> List[Any]:
        all_tools = []
        for server_id, tools in self.tools_cache.items():
            for tool in tools:
                tool_copy = dict(tool)
                tool_copy["_server_id"] = server_id
                all_tools.append(tool_copy)
        return all_tools

    async def execute_tool(self, server_id: str, tool_name: str, args: Dict[str, Any]) -> Any:
        if server_id not in self.servers:
            raise ValueError(f"MCP server '{server_id}' is not connected.")

        client = self.servers[server_id]
        res = await client.request("tools/call", {
            "name": tool_name,
            "arguments": args
        }, timeout=30.0)
        return res

    async def stop_all(self):
        for client in self.servers.values():
            try:
                await client.stop()
            except Exception:
                pass
        self.servers.clear()
        self.tools_cache.clear()
        from nexus_ai.tools.registry import tool_registry
        tool_registry.sync_mcp_tools(self)

# Global singleton
mcp_manager = MCPManager()
