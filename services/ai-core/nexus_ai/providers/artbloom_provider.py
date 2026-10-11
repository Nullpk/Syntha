from typing import List, Dict, Any, AsyncIterable
from .base import LLMProvider, ChatRequest, ChatResponse
from .openai_provider import OpenAIProvider

class ArtbloomProvider(LLMProvider):
    def __init__(self, api_key: str = None):
        # Wraps the OpenAIProvider but points it to the Artbloom API
        self.provider = OpenAIProvider(api_key=api_key, base_url="https://api.artbloom.tech/v1")

    @property
    def id(self) -> str:
        return "artbloom"

    @property
    def name(self) -> str:
        return "Artbloom"

    async def list_models(self) -> List[Dict[str, Any]]:
        models = await self.provider.list_models()
        # Override provider ID for UI mapping
        for m in models:
            m["provider"] = self.id
        return models

    async def chat(self, request: ChatRequest) -> ChatResponse:
        return await self.provider.chat(request)

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        async for chunk in self.provider.stream_chat(request):
            yield chunk

    def supports_tools(self) -> bool:
        return self.provider.supports_tools()
