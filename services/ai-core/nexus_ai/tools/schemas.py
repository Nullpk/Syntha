from typing import Any, Dict, List, Optional, Union
from enum import Enum
import uuid
import time
from pydantic import BaseModel, Field

class ToolParameterType(str, Enum):
    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    OBJECT = "object"
    ARRAY = "array"

class ToolParameter(BaseModel):
    name: str
    type: ToolParameterType = ToolParameterType.STRING
    description: str
    required: bool = True
    default: Optional[Any] = None
    enum: Optional[List[str]] = None

class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: List[ToolParameter] = Field(default_factory=list)
    permission_tier: str = "READ_ONLY" # READ_ONLY, LOW_RISK_WRITE, SENSITIVE, HIGH_RISK
    required_permissions: List[str] = Field(default_factory=list)
    idempotent: bool = False
    input_schema: Optional[Dict[str, Any]] = None

    def to_openai_schema(self) -> Dict[str, Any]:
        """Convert tool definition to standard OpenAI function-calling format."""
        if self.input_schema is not None:
            return {"type": "function", "function": {"name": self.name,
                "description": self.description, "parameters": self.input_schema}}
        properties: Dict[str, Any] = {}
        required: List[str] = []
        for p in self.parameters:
            prop: Dict[str, Any] = {
                "type": p.type.value,
                "description": p.description,
            }
            if p.enum:
                prop["enum"] = p.enum
            if p.default is not None:
                prop["default"] = p.default
            properties[p.name] = prop
            if p.required:
                required.append(p.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

class ToolInvocation(BaseModel):
    id: str = Field(default_factory=lambda: f"call_{uuid.uuid4().hex[:12]}")
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    task_id: Optional[str] = None
    step_id: Optional[str] = None
    caller: str = "agent"
    created_at: float = Field(default_factory=time.time)

class ToolResult(BaseModel):
    invocation_id: str
    tool_name: str
    success: bool
    output: Any = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    duration_ms: float = 0.0
    artifacts: List[Dict[str, Any]] = Field(default_factory=list)
    verified: bool = False
