from typing import Dict, Any, List
from nexus_ai.tools.schemas import ToolDefinition, ToolParameter, ToolParameterType
from nexus_ai.automation.computer import computer_control

def get_system_tools_definitions() -> List[ToolDefinition]:
    return [
        ToolDefinition(
            name="run_command",
            description="Execute a shell command through the secure system execution engine with permission check and timeout.",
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

async def execute_run_command(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    command = args.get("command")
    if not command:
        raise ValueError("Missing 'command' argument")
    
    cwd = args.get("working_directory") or workspace_root
    timeout = int(args.get("timeout", 30))
    
    result = await computer_control.run_command(
        command=command,
        working_directory=cwd,
        timeout=timeout,
        workspace_root=workspace_root
    )
    return result
