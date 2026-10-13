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
        gemini_defaults = [
            {"id": "gemini-2.5-pro", "name": "Gemini 2.5 Pro (Flagship Reasoning)", "provider": self.id},
            {"id": "gemini-2.5-flash", "name": "Gemini 2.5 Flash (Agentic & Fast)", "provider": self.id},
            {"id": "gemini-2.0-flash", "name": "Gemini 2.0 Flash (Multimodal Live)", "provider": self.id},
            {"id": "gemini-2.0-flash-thinking-exp", "name": "Gemini 2.0 Flash Thinking", "provider": self.id},
        ]
        try:
            models = await self.provider.list_models()
            for m in models:
                m["provider"] = self.id
            return models if models else gemini_defaults
        except Exception:
            return gemini_defaults

    async def chat(self, request: ChatRequest) -> ChatResponse:
        # Default to a Gemini model if the request specifies a generic/GPT model
        if request.model.startswith("gpt-") or request.model == "mock-gpt" or not request.model:
            request.model = "gemini-2.5-flash"
        return await self.provider.chat(request)

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        if request.model.startswith("gpt-") or request.model == "mock-gpt" or not request.model:
            request.model = "gemini-2.5-flash"
        async for chunk in self.provider.stream_chat(request):
            yield chunk

    def supports_tools(self) -> bool:
        return self.provider.supports_tools()
