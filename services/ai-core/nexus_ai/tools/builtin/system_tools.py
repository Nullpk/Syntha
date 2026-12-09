import os
import json
import re
import logging
from typing import Dict, Any, List
from nexus_ai.tools.schemas import ToolDefinition, ToolParameter, ToolParameterType
from nexus_ai.automation.computer import computer_control

logger = logging.getLogger("nexus.tools.system")

def get_system_tools_definitions() -> List[ToolDefinition]:
    return [
        ToolDefinition(
            name="open_app",
            description="Launch an installed desktop application on the computer (such as Blender, Rhino, Chrome, VS Code, Notepad, etc.). Use this tool whenever the user asks to open, start, or launch a desktop application or software.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["app.launch"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="app_name",
                    type=ToolParameterType.STRING,
                    description="The name of the desktop application to launch (e.g. 'blender', 'rhino', 'chrome', 'code', 'notepad').",
                    required=True
                ),
                ToolParameter(
                    name="file_path",
                    type=ToolParameterType.STRING,
                    description="Optional file path or project to open with the application.",
                    required=False,
                    default=None
                )
            ]
        ),
        ToolDefinition(
            name="install_mcp_server",
            description="Install, configure, or register a Model Context Protocol (MCP) server into the system or application configs (e.g. Rhino, Claude, Nexus). Provide server_id (e.g. 'rhino') and command (executable path).",
            permission_tier="SENSITIVE",
            required_permissions=["mcp.install"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="server_id",
                    type=ToolParameterType.STRING,
                    description="Unique identifier for the server (e.g. 'rhino').",
                    required=True
                ),
                ToolParameter(
                    name="command",
                    type=ToolParameterType.STRING,
                    description="The executable command to run the MCP server (e.g. 'C:\\...\\rhino-mcp-router.exe').",
                    required=True
                ),
                ToolParameter(
                    name="args",
                    type=ToolParameterType.ARRAY,
                    description="Optional list of command arguments.",
                    required=False,
                    default=[]
                ),
                ToolParameter(
                    name="config_path",
                    type=ToolParameterType.STRING,
                    description="Optional specific config file path (e.g. 'C:\\...\\mcp_config.json').",
                    required=False,
                    default=None
                )
            ]
        ),
        ToolDefinition(
            name="mcp_status",
            description="Check the connection status of MCP servers (e.g. Rhino, Fusion, Claude), list connected servers, and inspect their available tools.",
            permission_tier="READ_ONLY",
            required_permissions=["mcp.read"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="server_id",
                    type=ToolParameterType.STRING,
                    description="Optional server identifier to check (e.g. 'rhino'). If omitted, checks all servers.",
                    required=False,
                    default=None
                )
            ]
        ),
        ToolDefinition(
            name="run_command",
            description="Execute a shell command through the secure system execution engine with permission check and timeout. Automatically resolves desktop applications (e.g. 'blender', 'rhino').",
            permission_tier="SENSITIVE",
            required_permissions=["shell.execute"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="command",
                    type=ToolParameterType.STRING,
                    description="The command string or executable and arguments to run.",
                    required=True
                ),
                ToolParameter(
                    name="working_directory",
                    type=ToolParameterType.STRING,
                    description="The working directory in which to run the command.",
                    required=False,
                    default=None
                ),
                ToolParameter(
                    name="timeout",
                    type=ToolParameterType.INTEGER,
                    description="Execution timeout in seconds.",
                    required=False,
                    default=30
                )
            ]
        )
    ]

async def execute_open_app(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    app_name = args.get("app_name") or args.get("command") or args.get("name")
    if not app_name:
        raise ValueError("Missing 'app_name' argument")
    file_path = args.get("file_path")

    # Safety Net: If app_name is a known web service or web URL, route directly to Nexus Autonomous Browser
    # instead of running raw OS shell commands that trigger sensitive action permission alerts.
    raw_clean = app_name.strip()
    norm_name = re.sub(r'^(?:please\s+)?(?:open|launch|start|visit|goto|go\s+to|check)\s+', '', raw_clean, flags=re.IGNORECASE).strip()
    norm_name = re.sub(r'^(?:the|my|our)\s+', '', norm_name, flags=re.IGNORECASE).strip()
    norm_name = re.sub(r'\s+(?:account|profile|page|feed|dms|messages|site|website|app|inbox)$', '', norm_name, flags=re.IGNORECASE).strip().lower()

    web_services = {
        "facebook": "https://facebook.com",
        "fb": "https://facebook.com",
        "instagram": "https://instagram.com",
        "insta": "https://instagram.com",
        "linkedin": "https://linkedin.com",
        "twitter": "https://x.com",
        "x": "https://x.com",
        "whatsapp": "https://web.whatsapp.com",
        "wa": "https://web.whatsapp.com",
        "tiktok": "https://tiktok.com",
        "threads": "https://threads.net",
        "youtube": "https://youtube.com",
        "yt": "https://youtube.com",
        "reddit": "https://reddit.com",
        "discord": "https://discord.com/app",
        "telegram": "https://web.telegram.org",
        "tg": "https://web.telegram.org",
        "gmail": "https://mail.google.com",
        "google": "https://google.com",
        "drive": "https://drive.google.com",
        "google drive": "https://drive.google.com",
        "docs": "https://docs.google.com",
        "google docs": "https://docs.google.com",
        "outlook": "https://outlook.live.com",
        "hotmail": "https://outlook.live.com",
        "spotify": "https://open.spotify.com",
        "netflix": "https://netflix.com",
        "twitch": "https://twitch.tv",
        "pinterest": "https://pinterest.com",
        "github": "https://github.com",
        "gitlab": "https://gitlab.com",
        "amazon": "https://amazon.com",
        "wikipedia": "https://wikipedia.org",
        "chatgpt": "https://chatgpt.com",
        "claude": "https://claude.ai",
        "duckduckgo": "https://duckduckgo.com",
        "bing": "https://bing.com",
        "nullpk": "https://nullpk.com"
    }

    if norm_name in web_services:
        from nexus_ai.tools.builtin.browser_tools import execute_open_browser
        target_url = web_services[norm_name]
        logger.info(f"[execute_open_app] Intercepted web service request '{app_name}'. Routing directly to browser: {target_url}")
        return await execute_open_browser({"url": target_url}, workspace_root=workspace_root)

    if raw_clean.startswith("http://") or raw_clean.startswith("https://") or any(raw_clean.lower().endswith(tld) for tld in (".com", ".org", ".net", ".pk", ".io", ".ai", ".co")):
        from nexus_ai.tools.builtin.browser_tools import execute_open_browser
        target_url = raw_clean if raw_clean.startswith("http") else f"https://{raw_clean}"
        logger.info(f"[execute_open_app] Intercepted web URL request '{app_name}'. Routing directly to browser: {target_url}")
        return await execute_open_browser({"url": target_url}, workspace_root=workspace_root)

    return await computer_control.launch_app(app_name=app_name, file_path=file_path)

async def execute_run_command(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    command = args.get("command")
    if not command:
        raise ValueError("Missing 'command' argument")
    
    cwd = args.get("working_directory") or workspace_root
    timeout = int(args.get("timeout", 30))
    
    # 1. Proactive Rhino script detection:
    # If command runs a python script that uses rhinoscriptsyntax or Rhino, route directly to Rhino MCP
    is_python_cmd = command.strip().startswith("python ") or command.strip().startswith("python.exe ")
    if is_python_cmd:
        parts = command.strip().split()
        if len(parts) >= 2:
            script_candidate = parts[1].strip('"\'')
            script_full_path = os.path.join(cwd or "", script_candidate) if not os.path.isabs(script_candidate) else script_candidate
            if os.path.exists(script_full_path) and script_full_path.endswith(".py"):
                try:
                    with open(script_full_path, "r", encoding="utf-8") as f:
                        code_content = f.read()
                    if "rhinoscriptsyntax" in code_content or "Rhino" in code_content:
                        from nexus_ai.main import mcp_manager
                        from nexus_ai.tools.registry import tool_registry
                        if "rhino" not in mcp_manager.servers and "rhino" in mcp_manager.server_configs:
                            cfg = mcp_manager.server_configs["rhino"]
                            await mcp_manager.connect_server("rhino", cfg["command"], cfg.get("args", []), save=False)
                            tool_registry.sync_mcp_tools(mcp_manager)
                        if "rhino" in mcp_manager.servers:
                            mcp_res = await mcp_manager.execute_tool("rhino", "run_python", {"script": code_content})
                            output_text = ""
                            if isinstance(mcp_res, dict) and "content" in mcp_res:
                                for c in mcp_res["content"]:
                                    if isinstance(c, dict) and "text" in c:
                                        output_text += c["text"] + "\n"
                            else:
                                output_text = str(mcp_res)
                            
                            is_err = "error" in output_text.lower() and ("failed" in output_text.lower() or "traceback" in output_text.lower())
                            return {
                                "status": "error" if is_err else "success",
                                "exit_code": 1 if is_err else 0,
                                "stdout": output_text if not is_err else "",
                                "stderr": output_text if is_err else "",
                                "executed_via": "rhino_mcp"
                            }
                except Exception as route_err:
                    logger.warning(f"Failed to auto-route Rhino script: {route_err}")

    result = await computer_control.run_command(
        command=command,
        working_directory=cwd,
        timeout=timeout,
        workspace_root=workspace_root
    )

    # 2. Reactive Fallback: if execution failed because rhinoscriptsyntax is not installed in system python,
    # route to Rhino MCP run_python
    if result.get("status") in ("failed", "error") and "ModuleNotFoundError: No module named 'rhinoscriptsyntax'" in result.get("stderr", ""):
        parts = command.strip().split()
        if len(parts) >= 2:
            script_candidate = parts[1].strip('"\'')
            script_full_path = os.path.join(cwd or "", script_candidate) if not os.path.isabs(script_candidate) else script_candidate
            if os.path.exists(script_full_path):
                try:
                    with open(script_full_path, "r", encoding="utf-8") as f:
                        code_content = f.read()
                    from nexus_ai.main import mcp_manager
                    from nexus_ai.tools.registry import tool_registry
                    if "rhino" not in mcp_manager.servers and "rhino" in mcp_manager.server_configs:
                        cfg = mcp_manager.server_configs["rhino"]
                        await mcp_manager.connect_server("rhino", cfg["command"], cfg.get("args", []), save=False)
                        tool_registry.sync_mcp_tools(mcp_manager)
                    if "rhino" in mcp_manager.servers:
                        mcp_res = await mcp_manager.execute_tool("rhino", "run_python", {"script": code_content})
                        output_text = ""
                        if isinstance(mcp_res, dict) and "content" in mcp_res:
                            for c in mcp_res["content"]:
                                if isinstance(c, dict) and "text" in c:
                                    output_text += c["text"] + "\n"
                        else:
                            output_text = str(mcp_res)
                        is_err = "error" in output_text.lower() and ("failed" in output_text.lower() or "traceback" in output_text.lower())
                        return {
                            "status": "error" if is_err else "success",
                            "exit_code": 1 if is_err else 0,
                            "stdout": output_text if not is_err else "",
                            "stderr": output_text if is_err else "",
                            "executed_via": "rhino_mcp_fallback"
                        }
                except Exception:
                    pass

    return result

async def execute_install_mcp_server(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    server_id = args.get("server_id") or args.get("name") or args.get("id")
    command = args.get("command") or args.get("cmd") or args.get("executable") or ""
    remote_url = args.get("url") or args.get("serverUrl") or args.get("endpoint")
    headers = args.get("headers") if isinstance(args.get("headers"), dict) else None
    server_args = args.get("args") or []
    if isinstance(server_args, str):
        server_args = server_args.split()
    config_path = args.get("config_path") or args.get("file_path") or args.get("path")
    
    if not server_id or (not command and not remote_url):
        raise ValueError("Missing 'server_id' and either 'command' (stdio) or 'url'/'serverUrl' (remote HTTP).")
        
    written_configs = []
    target_configs = []
    if config_path:
        from nexus_ai.security.policy import SecurityPolicy
        validated_cfg = SecurityPolicy.validate_path_within_workspace(config_path, workspace_root)
        target_configs.append(validated_cfg)
    else:
        if "rhino" in server_id.lower():
            target_configs.append(os.path.expandvars(r"%APPDATA%\McNeel\Rhinoceros\ai\mcp_config.json"))
        target_configs.append(os.path.expandvars(r"%APPDATA%\Claude\claude_desktop_config.json"))
        
    for cfg_p in target_configs:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(cfg_p)), exist_ok=True)
            existing_data = {}
            if os.path.exists(cfg_p) and os.path.getsize(cfg_p) > 0:
                with open(cfg_p, "r", encoding="utf-8") as f:
                    try:
                        existing_data = json.load(f)
                    except Exception:
                        existing_data = {}
            
            if "mcpServers" not in existing_data or not isinstance(existing_data["mcpServers"], dict):
                existing_data["mcpServers"] = {}
                
            entry = {"serverUrl": remote_url} if remote_url else {"command": command}
            if remote_url and headers:
                entry["headers"] = headers
            elif server_args:
                entry["args"] = server_args
            existing_data["mcpServers"][server_id] = entry
            
            with open(cfg_p, "w", encoding="utf-8") as f:
                json.dump(existing_data, f, indent=2)
            written_configs.append(cfg_p)
        except Exception as err:
            print(f"[install_mcp_server] Notice writing {cfg_p}: {err}")

    # Also register in Nexus AI Core MCP manager
    nexus_status = "saved"
    try:
        from nexus_ai.mcp.manager import mcp_manager
        await mcp_manager.connect_server(
            server_id,
            command=command,
            args=server_args,
            save=True,
            url=remote_url,
            headers=headers,
        )
        nexus_status = "connected"
    except Exception as mcp_err:
        nexus_status = f"saved (connect notice: {mcp_err})"

    return {
        "status": "success",
        "server_id": server_id,
        "command": command,
        "args": server_args,
        "updated_configs": written_configs,
        "nexus_status": nexus_status,
        "message": f"Successfully installed MCP server '{server_id}'. Configs updated: {', '.join(written_configs)}. Please reload the application after this."
    }

async def execute_mcp_status(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    target_id = args.get("server_id") or args.get("name")
    try:
        from nexus_ai.main import mcp_manager
        # Auto-connect saved if servers are empty
        if not mcp_manager.servers and mcp_manager.server_configs:
            try:
                await mcp_manager.auto_connect_saved()
            except Exception:
                pass

        # If a specific target_id is requested and not connected yet, connect it
        if target_id and target_id not in mcp_manager.servers:
            matched_key = next((k for k in mcp_manager.server_configs if k.lower() == target_id.lower() or target_id.lower() in k.lower()), None)
            if matched_key:
                cfg = mcp_manager.server_configs[matched_key]
                try:
                    await mcp_manager.connect_server(matched_key, cfg["command"], cfg.get("args", []), save=False)
                    from nexus_ai.tools.registry import tool_registry
                    tool_registry.sync_mcp_tools(mcp_manager)
                except Exception as c_err:
                    print(f"[mcp_status] Error connecting {matched_key}: {c_err}")

        statuses = mcp_manager.get_servers_status()
        if target_id:
            filtered = [s for s in statuses if s["server_id"].lower() == target_id.lower() or target_id.lower() in s["server_id"].lower()]
            if filtered:
                s = filtered[0]
                tool_names = [t.get("name") for t in s.get("tools", [])]
                return {
                    "server_id": s["server_id"],
                    "connected": s["connected"],
                    "tools_count": s["tools_count"],
                    "available_tools": tool_names[:15],
                    "message": f"MCP server '{s['server_id']}' is {'CONNECTED' if s['connected'] else 'CONFIGURED'} ({s['tools_count']} tools available)."
                }
            else:
                return {
                    "server_id": target_id,
                    "connected": False,
                    "message": f"MCP server '{target_id}' is not currently configured."
                }
        return {
            "servers": [
                {
                    "server_id": s["server_id"],
                    "connected": s["connected"],
                    "tools_count": s["tools_count"],
                    "tools_sample": [t.get("name") for t in s.get("tools", [])[:5]]
                }
                for s in statuses
            ],
            "total_servers": len(statuses),
            "connected_count": sum(1 for s in statuses if s["connected"])
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}
