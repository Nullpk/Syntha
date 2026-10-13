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
