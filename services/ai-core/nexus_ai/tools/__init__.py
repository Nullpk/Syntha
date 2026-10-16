from .schemas import (
    ToolDefinition,
    ToolParameter,
    ToolParameterType,
    ToolInvocation,
    ToolResult
)

def __getattr__(name):
    if name in ("tool_registry", "ToolRegistry"):
        from .registry import tool_registry, ToolRegistry
        return tool_registry if name == "tool_registry" else ToolRegistry
    if name in ("tool_dispatcher", "ToolDispatcher", "ApprovalRequiredException"):
        from .dispatcher import tool_dispatcher, ToolDispatcher, ApprovalRequiredException
        if name == "tool_dispatcher":
            return tool_dispatcher
        if name == "ToolDispatcher":
            return ToolDispatcher
        return ApprovalRequiredException
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

__all__ = [
    "ToolDefinition",
    "ToolParameter",
    "ToolParameterType",
    "ToolInvocation",
    "ToolResult",
    "tool_registry",
    "ToolRegistry",
    "tool_dispatcher",
    "ToolDispatcher",
    "ApprovalRequiredException"
]
