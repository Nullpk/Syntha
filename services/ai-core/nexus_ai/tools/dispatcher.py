import time
import logging
from typing import Dict, Any, Optional
from nexus_ai.tools.schemas import ToolInvocation, ToolResult, ToolDefinition
from nexus_ai.tools.registry import ToolRegistry, tool_registry
from nexus_ai.security.permissions import PermissionEngine, PermissionTier
from nexus_ai.security.policy import ExecutionPolicy, SecurityEngine, ActionTier
from nexus_ai.security.audit import audit_logger

logger = logging.getLogger("nexus.tools.dispatcher")

def normalize_arguments(tool_def, arguments):
    """Apply declared optional defaults and reject invalid named parameter types."""
    if not isinstance(arguments, dict):
        raise ValueError('Tool arguments must be a JSON object with named parameters, not a positional list.')
    normalized = dict(arguments)
    types = {'string': lambda v: isinstance(v, str), 'integer': lambda v: type(v) is int,
             'number': lambda v: type(v) in (int, float), 'boolean': lambda v: type(v) is bool,
             'object': lambda v: isinstance(v, dict), 'array': lambda v: isinstance(v, list)}
    for parameter in tool_def.parameters:
        value = normalized.get(parameter.name)
        if value is None:
            if parameter.required:
                raise ValueError(f"Required parameter '{parameter.name}' cannot be missing or null.")
            normalized.pop(parameter.name, None)
            if parameter.default is not None:
                normalized[parameter.name] = parameter.default
            continue
        kind = parameter.type.value
        if not types[kind](value):
            raise ValueError(f"Parameter '{parameter.name}' must be {kind}; received {type(value).__name__}.")
        if parameter.enum and value not in parameter.enum:
            raise ValueError(f"Parameter '{parameter.name}' must be one of {parameter.enum}.")
    return normalized

class ApprovalRequiredException(Exception):
    def __init__(self, invocation: ToolInvocation, tool_def: ToolDefinition, message: str):
        super().__init__(message)
        self.invocation = invocation
        self.tool_def = tool_def

class ToolDispatcher:
    def __init__(self, registry: ToolRegistry = tool_registry):
        self.registry = registry

    async def dispatch(
        self,
        invocation: ToolInvocation,
        policy: Optional[ExecutionPolicy] = None,
        workspace_root: Optional[str] = None,
        is_pre_approved: bool = False
    ) -> ToolResult:
        start_time = time.time()
        tool_name = invocation.tool_name

        # 1. Check if tool exists
        tool_def = self.registry.get_tool(tool_name)
        if not tool_def:
            duration_ms = (time.time() - start_time) * 1000
            audit_logger.log_action(
                action="tool_not_found",
                details={"tool_name": tool_name},
                status="error"
            )
            return ToolResult(
                invocation_id=invocation.id,
                tool_name=tool_name,
                success=False,
                error=f"Tool '{tool_name}' is not registered.",
                duration_ms=duration_ms
            )

        handler = self.registry.get_handler(tool_name)
        if not handler:
            duration_ms = (time.time() - start_time) * 1000
            return ToolResult(
                invocation_id=invocation.id,
                tool_name=tool_name,
                success=False,
                error=f"No execution handler registered for tool '{tool_name}'.",
                duration_ms=duration_ms
            )

        # Normalize before approval so the approved invocation is what executes.
        try:
            invocation.arguments = normalize_arguments(tool_def, invocation.arguments)
        except ValueError as exc:
            return ToolResult(invocation_id=invocation.id, tool_name=tool_name, success=False,
                              error=str(exc), error_code='INVALID_ARGUMENTS')

        # 3. Evaluate security policy & approval
        exec_policy = policy or ExecutionPolicy()
        tier_enum = ActionTier.from_str(tool_def.permission_tier)
        
        # Check policy approval requirements
        if not is_pre_approved and exec_policy.requires_approval_for_tier(tier_enum):
            audit_logger.log_action(
                action="tool_approval_required",
                details={"tool_name": tool_name, "tier": tool_def.permission_tier},
                status="pending"
            )
            raise ApprovalRequiredException(
                invocation=invocation,
                tool_def=tool_def,
                message=f"Action '{tool_name}' requires user authorization (Tier: {tool_def.permission_tier})."
            )

        # 4. Check workspace boundaries for filesystem tools
        effective_workspace = (
            workspace_root
            if workspace_root is not None
            else (
                exec_policy.allowed_workspaces[0]
                if getattr(exec_policy, "has_explicit_workspaces", False) and exec_policy.allowed_workspaces
                else None
            )
        )
        
        # 5. Execute handler
        try:
            output = await handler(invocation.arguments, effective_workspace)
            duration_ms = (time.time() - start_time) * 1000

            is_success = True
            err_msg = None

            if isinstance(output, dict):
                # Handle standard shell / command outputs
                if output.get("error") or output.get("success") is False or output.get("isError") or output.get("status") in ("error", "failed", "blocked", "unavailable"):
                    is_success = False
                    err_msg = output.get("stderr") or output.get("error") or f"Tool '{tool_name}' failed with status: {output.get('status')}"
                elif output.get("exit_code") is not None and output.get("exit_code") != 0:
                    is_success = False
                    err_msg = output.get("stderr") or output.get("error") or f"Process exited with non-zero code {output.get('exit_code')}"
                elif "content" in output and isinstance(output["content"], list):
                    # Handle MCP outputs containing error payload
                    for item in output["content"]:
                        if isinstance(item, dict) and "text" in item:
                            txt = item["text"]
                            if '"error":"Failed"' in txt or '"error": "Failed"' in txt:
                                is_success = False
                                err_msg = txt

            audit_logger.log_action(
                action=f"tool_exec_{tool_name}",
                details={"arguments": invocation.arguments, "error": err_msg} if not is_success else {"arguments": invocation.arguments},
                status="success" if is_success else "error"
            )

            return ToolResult(
                invocation_id=invocation.id,
                tool_name=tool_name,
                success=is_success,
                output=output,
                error=err_msg,
                error_code='TOOL_ERROR' if not is_success else None,
                duration_ms=duration_ms,
                verified=is_success
            )
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            err_msg = str(e)
            logger.error(f"Error executing tool {tool_name}: {err_msg}", exc_info=True)
            
            audit_logger.log_action(
                action=f"tool_exec_{tool_name}",
                details={"arguments": invocation.arguments, "error": err_msg},
                status="error"
            )

            return ToolResult(
                invocation_id=invocation.id,
                tool_name=tool_name,
                success=False,
                error=err_msg,
                error_code='NOT_FOUND' if isinstance(e, FileNotFoundError) else 'TOOL_EXCEPTION',
                duration_ms=duration_ms,
                verified=False
            )

# Global singleton dispatcher
tool_dispatcher = ToolDispatcher()
