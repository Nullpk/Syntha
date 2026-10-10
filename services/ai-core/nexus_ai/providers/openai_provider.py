import os
from typing import List, Dict, Any, AsyncIterable
from openai import AsyncOpenAI
from .base import LLMProvider, ChatRequest, ChatResponse

class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str = None, base_url: str = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url
        self.client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url) if self.api_key else None

    @property
    def id(self) -> str:
        return "openai"

    @property
    def name(self) -> str:
        return "OpenAI"

    async def list_models(self) -> List[Dict[str, Any]]:
        if not self.client:
            return []
        try:
            models = await self.client.models.list()
            return [{"id": m.id, "name": m.id, "provider": self.id} for m in models.data]
        except Exception:
            return []

    async def chat(self, request: ChatRequest) -> ChatResponse:
        if not self.client:
            import asyncio
            await asyncio.sleep(1)
            last_msg = request.messages[-1].content if request.messages else ""
            return ChatResponse(
                content=f"[DEMO MODE]: I received your message: '{last_msg}'. (Configure OPENAI_API_KEY to activate actual LLM responses.)",
                model="mock-gpt",
                usage=None
            )
            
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
        if not self.client:
            raise ValueError("OpenAI API key not configured")
            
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
