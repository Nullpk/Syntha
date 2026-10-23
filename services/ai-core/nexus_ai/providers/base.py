from abc import ABC, abstractmethod
from typing import List, Dict, Any, AsyncIterable, Optional
from pydantic import BaseModel, ConfigDict
from nexus_ai.providers.exceptions import (
    ModelErrorCode,
    ModelInferenceError,
    ModelNotFoundError,
    ModelLoadFailedError,
    ModelUnavailableError,
    InferenceFailedError,
    InferenceTimeoutError,
    ContextLimitExceededError,
    InvalidGenerationError,
    UnsupportedCapabilityError,
    GpuOutOfMemoryError,
    RequestCancelledError,
)

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    model: str
    messages: List[ChatMessage]
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    stream: bool = False
    metadata: Optional[Dict[str, Any]] = None

class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    content: str
    model: str
    usage: Optional[Dict[str, Any]] = None
    tools_used: Optional[List[Dict[str, Any]]] = None
    task_id: Optional[str] = None
    task_status: Optional[str] = None
    steps: Optional[List[Dict[str, Any]]] = None
    pending_approvals: Optional[List[Dict[str, Any]]] = None

class LLMProvider(ABC):
    @property
    @abstractmethod
    def id(self) -> str:
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @abstractmethod
    async def list_models(self) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def chat(self, request: ChatRequest) -> ChatResponse:
        pass

    @abstractmethod
    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        pass
        
    @abstractmethod
    def supports_tools(self) -> bool:
        pass
