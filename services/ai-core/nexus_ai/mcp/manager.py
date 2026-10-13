import json
import os
import asyncio
from typing import Dict, Any, List
from .client import StdioMCPClient

class MCPManager:
    def __init__(self, config_file: str = None):
        self.servers: Dict[str, StdioMCPClient] = {}
        self.tools_cache: Dict[str, List[Any]] = {}
        self.server_configs: Dict[str, Dict[str, Any]] = {}
        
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
                print(f"[MCPManager] Error loading config: {e}")
                self.server_configs = {}

    def _save_configs(self):
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(self.server_configs, f, indent=2)
        except Exception as e:
            print(f"[MCPManager] Error saving config: {e}")

    async def auto_connect_saved(self):
        """Attempts to reconnect previously configured MCP servers in the background."""
        for server_id, cfg in list(self.server_configs.items()):
            if cfg.get("enabled", True):
                try:
                    await self.connect_server(server_id, cfg["command"], cfg.get("args", []), save=False)
                    print(f"[MCPManager] Reconnected saved server: {server_id}")
                except Exception as e:
                    print(f"[MCPManager] Could not auto-connect saved server {server_id}: {e}")

    async def connect_server(self, server_id: str, command: str, args: List[str], save: bool = True):
        # If already running, stop old instance
        if server_id in self.servers:
            try:
                await self.servers[server_id].stop()
            except Exception:
                pass
            del self.servers[server_id]

        client = StdioMCPClient(command, args)
        await client.start()
        self.servers[server_id] = client

        # Discover tools immediately
        try:
            res = await client.request("tools/list", timeout=15.0)
            if res and "tools" in res:
                self.tools_cache[server_id] = res["tools"]
            else:
                self.tools_cache[server_id] = []
        except Exception as e:
            print(f"[MCPManager] Warning: tools/list failed for {server_id}: {e}")
            self.tools_cache[server_id] = []

        if save:
            self.server_configs[server_id] = {
                "command": command,
                "args": args,
                "enabled": True
            }
            self._save_configs()

        return {
            "status": "connected",
            "server_id": server_id,
            "command": command,
            "args": args,
            "tools_count": len(self.tools_cache.get(server_id, []))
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

        if remove_config and server_id in self.server_configs:
            del self.server_configs[server_id]
            self._save_configs()

        return {"status": "disconnected", "server_id": server_id}

    def get_servers_status(self) -> List[Dict[str, Any]]:
        result = []
        # Union of currently connected and saved configurations
        all_ids = set(list(self.servers.keys()) + list(self.server_configs.keys()))
        for sid in all_ids:
            is_connected = sid in self.servers and self.servers[sid].process is not None
            cfg = self.server_configs.get(sid, {})
            cmd = cfg.get("command", getattr(self.servers.get(sid), "raw_command", ""))
            args = cfg.get("args", getattr(self.servers.get(sid), "args", []))
            tools = self.tools_cache.get(sid, [])
            
            result.append({
                "server_id": sid,
                "connected": is_connected,
                "command": cmd,
                "args": args,
                "tools_count": len(tools),
                "tools": tools,
                "last_error": getattr(self.servers.get(sid), "last_error", "")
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
            raise ValueError(f"Server '{server_id}' not connected")

        client = self.servers[server_id]
        res = await client.request("tools/call", {
            "name": tool_name,
            "arguments": args
        })
        return res

    async def stop_all(self):
        for client in self.servers.values():
            try:
                await client.stop()
            except Exception:
                pass
        self.servers.clear()
        self.tools_cache.clear()
