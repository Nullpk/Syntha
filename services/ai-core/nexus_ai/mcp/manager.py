from typing import Dict, Any, List
from .client import StdioMCPClient

class MCPManager:
    def __init__(self):
        self.servers: Dict[str, StdioMCPClient] = {}
        self.tools_cache: Dict[str, List[Any]] = {}

    async def connect_server(self, server_id: str, command: str, args: List[str]):
        client = StdioMCPClient(command, args)
        await client.start()
        self.servers[server_id] = client
        
        # Discover tools immediately
        res = await client.request("tools/list")
        if res and "tools" in res:
            self.tools_cache[server_id] = res["tools"]
            
        return {"status": "connected", "tools_count": len(self.tools_cache.get(server_id, []))}

    def get_all_tools(self) -> List[Any]:
        all_tools = []
        for server_id, tools in self.tools_cache.items():
            for tool in tools:
                tool["_server_id"] = server_id  # Inject server_id so we know where to route it
                all_tools.append(tool)
        return all_tools

    async def execute_tool(self, server_id: str, tool_name: str, args: Dict[str, Any]) -> Any:
        if server_id not in self.servers:
            raise ValueError(f"Server {server_id} not connected")
        
        client = self.servers[server_id]
        res = await client.request("tools/call", {
            "name": tool_name,
            "arguments": args
        })
        return res
        
    async def stop_all(self):
        for client in self.servers.values():
            await client.stop()
