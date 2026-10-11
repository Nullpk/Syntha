from typing import List, Dict, Any, AsyncIterable
from .base import LLMProvider, ChatRequest, ChatResponse
from .openai_provider import OpenAIProvider

class GeminiProvider(LLMProvider):
    def __init__(self, api_key: str = None):
        # Gemini API supports OpenAI compatibility!
        self.provider = OpenAIProvider(api_key=api_key, base_url="https://generativelanguage.googleapis.com/v1beta/openai/")

    @property
    def id(self) -> str:
        return "gemini"

    @property
    def name(self) -> str:
        return "Google Gemini"

    async def list_models(self) -> List[Dict[str, Any]]:
        try:
            models = await self.provider.list_models()
            for m in models:
                m["provider"] = self.id
            return models
        except Exception:
            return [{"id": "gemini-1.5-flash", "name": "gemini-1.5-flash", "provider": self.id}]

    async def chat(self, request: ChatRequest) -> ChatResponse:
        # Default to a Gemini model if the request specifies a generic/GPT model
        if request.model.startswith("gpt-") or request.model == "mock-gpt":
            request.model = "gemini-1.5-flash"
        return await self.provider.chat(request)

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        if request.model.startswith("gpt-") or request.model == "mock-gpt":
            request.model = "gemini-1.5-flash"
        async for chunk in self.provider.stream_chat(request):
            yield chunk

    def supports_tools(self) -> bool:
        return self.provider.supports_tools()
