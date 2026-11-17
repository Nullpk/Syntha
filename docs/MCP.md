# Model Context Protocol (MCP) Integration

## 1. Overview
Nexus implements a host integration for the Anthropic Model Context Protocol (MCP). MCP allows local AI models and external agents to securely connect to external tools, resource repositories, and prompt templates over standard transports.

## 2. Supported Transports
- **Stdio Transport:** Spawns local child processes communicating over `stdin` and `stdout` using JSON-RPC 2.0 messages.
- **Server-Sent Events (SSE) / HTTP Transport:** Connects to remote or local HTTP MCP gateways.

## 3. Dynamic Tool Synchronization
When an MCP server connects:
1. `MCPManager` issues a `tools/list` RPC call.
2. Discovered tools are dynamically mapped to `ToolDefinition` instances.
3. Tools are registered into the unified `ToolRegistry` with the prefix `mcp_{tool_name}`.
4. Tool invocations are routed through the central `PermissionEngine` with the `mcp.execute` scope.

## 4. Security Sandbox
- MCP servers declare required commands and arguments.
- Environment variables containing API keys are mapped explicitly rather than inherited broadly.
- Unresponsive servers are terminated using timeout limits.
- `StdioMCPClient.request()` serializes `stdin` writes with an `asyncio.Lock`, and `MCPManager.stop_all()` terminates child processes on FastAPI shutdown.

## 5. Nexus Forge Stdio MCP Server (`nexus_ai.mcp.server`)
In addition to acting as an MCP host, Nexus provides a standalone stdio MCP server (`python -m nexus_ai.mcp.server`) so external agents (Antigravity, Claude Desktop, Cursor) can record trajectories and compile reusable Skills directly into The Forge:
- `nexus_record_trajectory`: Record completed `objective` + `steps` (optionally compiling a Skill immediately when `compile_skill=true`).
- `nexus_compile_skill`: Compile a recorded `trajectory_id` into a parameterized Skill (`services/ai-core/skills/*.json`).
- `nexus_list_skills`: List available compiled Skills.
- `nexus_list_trajectories`: List recent recorded trajectories.
