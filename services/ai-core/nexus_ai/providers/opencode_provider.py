from typing import List, Dict, Any, AsyncIterable, Optional
import os
import logging
import httpx
from openai import AsyncOpenAI
from .base import LLMProvider, ChatRequest, ChatResponse

logger = logging.getLogger("nexus.providers.opencode")

class OpenCodeProvider(LLMProvider):
    """
    OpenCode Engine and Protocol Provider.
    Supports integration with OpenCode-compatible coding agents, local server instances,
    or OpenAI/vLLM-compatible code-specialized endpoints.
    """
    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None):
        self.base_url = base_url or os.getenv("OPENCODE_BASE_URL", "http://localhost:4096/v1")
        self.api_key = api_key or os.getenv("OPENCODE_API_KEY", "opencode-local")
        self.client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)

    @property
    def id(self) -> str:
        return "opencode"

    @property
    def name(self) -> str:
        return "OpenCode Coding Engine"

    async def list_models(self) -> List[Dict[str, Any]]:
        try:
            models = await self.client.models.list()
            return [{"id": m.id, "name": f"OpenCode: {m.id}", "provider": self.id} for m in models.data]
        except Exception:
            # Fallback registered default code models
            return [
                {"id": "opencode/coder-32b", "name": "OpenCode Coder 32B", "provider": self.id},
                {"id": "opencode/coder-7b", "name": "OpenCode Coder 7B", "provider": self.id},
                {"id": "deepseek-coder", "name": "DeepSeek Coder (OpenCode)", "provider": self.id},
                {"id": "qwen-coder-2.5", "name": "Qwen2.5-Coder (OpenCode)", "provider": self.id}
            ]

    async def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            response = await self.client.chat.completions.create(
                model=request.model,
                messages=[{"role": m.role, "content": m.content} for m in request.messages],
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                stream=False
            )
            return ChatResponse(
                content=response.choices[0].message.content or "",
                model=response.model,
                usage=response.usage.model_dump() if response.usage and hasattr(response.usage, 'model_dump') else None
            )
        except Exception as e:
            # Raise structured infrastructure exception so orchestrator can handle or mark task as BLOCKED/FAILED
            logger.error(f"OpenCode infrastructure failure: {e}")
            raise RuntimeError(f"OpenCode provider unreachable or execution failed: {e}") from e

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        try:
            stream = await self.client.chat.completions.create(
                model=request.model,
                messages=[{"role": m.role, "content": m.content} for m in request.messages],
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                stream=True
            )
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            logger.error(f"OpenCode stream failure: {e}")
            raise RuntimeError(f"OpenCode stream failed: {e}") from e

    def supports_tools(self) -> bool:
        return True
