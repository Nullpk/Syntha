from typing import List, Dict, Any, AsyncIterable
from openai import AsyncOpenAI
from .base import LLMProvider, ChatRequest, ChatResponse

class OllamaProvider(LLMProvider):
    def __init__(self, base_url: str = "http://localhost:11434/v1"):
        self.base_url = base_url
        self.client = AsyncOpenAI(api_key="ollama", base_url=self.base_url)

    @property
    def id(self) -> str:
        return "ollama"

    @property
    def name(self) -> str:
        return "Ollama Local"

    async def list_models(self) -> List[Dict[str, Any]]:
        try:
            models = await self.client.models.list()
            return [{"id": m.id, "name": m.id, "provider": self.id} for m in models.data]
        except Exception:
            return []

    async def chat(self, request: ChatRequest) -> ChatResponse:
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
            usage=response.usage.dict() if response.usage else None
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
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

    def supports_tools(self) -> bool:
        return True
