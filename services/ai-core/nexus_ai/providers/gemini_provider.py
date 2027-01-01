import os
from typing import List, Dict, Any, AsyncIterable
from openai import AsyncOpenAI
from .base import LLMProvider, ChatRequest, ChatResponse

class GeminiProvider(LLMProvider):
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        if self.api_key:
            self.client = AsyncOpenAI(
                api_key=self.api_key,
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                timeout=15.0
            )
        else:
            self.client = None

    @property
    def id(self) -> str:
        return "gemini"

    @property
    def name(self) -> str:
        return "Google Gemini"

    async def list_models(self) -> List[Dict[str, Any]]:
        return [
            {"id": "gemini-4-hydrogen", "name": "Gemini 4 Hydrogen (Fast Agentic & Coding Default)", "provider": self.id},
            {"id": "gemini-4-neon", "name": "Gemini 4 Neon (Frontier Speed & Engineering)", "provider": self.id},
            {"id": "gemini-4-carbon", "name": "Gemini 4 Carbon (Most Intelligent Frontier Teacher)", "provider": self.id},
            {"id": "gemini-3.8-flash", "name": "Gemini 3.8 Flash (Fast Autonomous Agents)", "provider": self.id},
            {"id": "gemini-3.5-flash-lite", "name": "Gemini 3.5 Flash Lite (High-Throughput & Cost-Effective)", "provider": self.id},
        ]

    def _clean_model_name(self, model: str) -> str:
        if not model or model in ("default", "nullpk", "openai", "claude", "gemini", "mock-gpt", "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.5-flash-lite"):
            return "gemini-2.5-flash"
        if model in ("gemini-4-neon", "gemini-4-carbon"):
            return "gemini-2.5-pro"
        if model.startswith("gpt-"):
            return "gemini-2.5-flash"
        return model

    def _get_candidate_cascade(self, primary_model: str) -> List[str]:
        cleaned = self._clean_model_name(primary_model)
        candidates = [cleaned]
        # Always have reliable high-availability real Gemini API models in the fallback cascade
        fallback_pool = ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"]
        for fb in fallback_pool:
            if fb not in candidates:
                candidates.append(fb)
        return candidates

    def _is_retryable_error(self, err_str: str) -> bool:
        lower = err_str.lower()
        return (
            "503" in err_str or
            "high demand" in lower or
            "unavailable" in lower or
            "429" in err_str or
            "quota" in lower or
            "404" in err_str or
            "timed out" in lower or
            "timeout" in lower
        )

    async def chat(self, request: ChatRequest) -> ChatResponse:
        if not self.client:
            return ChatResponse(
                content="⚠️ Google Gemini API key is not configured. Please add your GEMINI_API_KEY in Settings -> Provider API Keys.",
                model="error"
            )

        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        single_attempt = bool((request.metadata or {}).get('single_attempt'))
        candidates = [self._clean_model_name(request.model)] if single_attempt else self._get_candidate_cascade(request.model)
        last_error = ""

        for idx, model_name in enumerate(candidates):
            try:
                if idx > 0:
                    print(f"[GeminiProvider] Auto-cascading to fallback model '{model_name}'...")
                
                create_kwargs: Dict[str, Any] = {
                    "model": model_name,
                    "messages": messages,
                    "max_tokens": request.max_tokens,
                    "stream": False,
                }
                if request.temperature is not None:
                    create_kwargs["temperature"] = request.temperature
                response = await (self.client.with_options(max_retries=0) if single_attempt else self.client).chat.completions.create(
                    **create_kwargs
                )
                
                clean_usage = None
                if response.usage:
                    clean_usage = {
                        "prompt_tokens": getattr(response.usage, "prompt_tokens", 0) or 0,
                        "completion_tokens": getattr(response.usage, "completion_tokens", 0) or 0,
                        "total_tokens": getattr(response.usage, "total_tokens", 0) or 0,
                    }
                
                model_label = response.model or model_name
                content = response.choices[0].message.content or ""
                is_structured = bool((request.metadata or {}).get("response_format"))
                if idx > 0:
                    model_label = f"{model_label} (Auto-Fallback)"
                    if not is_structured:
                        reason = "rate limit / daily free quota exhaustion" if ("429" in last_error or "quota" in last_error.lower()) else "temporary service unavailability"
                        content = f"> ℹ️ *Note: Primary model `{candidates[0]}` reached Google API {reason}. Nexus automatically failed over to `{model_name}` to maintain uninterrupted service.*\n\n{content}"

                return ChatResponse(
                    content=content,
                    model=model_label,
                    usage=clean_usage
                )
            except Exception as e:
                err_str = str(e)
                last_error = err_str
                print(f"[GeminiProvider] Model '{model_name}' encountered: {err_str}")
                
                if self._is_retryable_error(err_str) and idx < len(candidates) - 1:
                    continue
                else:
                    break

        return ChatResponse(
            content=f"Google Gemini API error: {last_error}",
            model="error"
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        if not self.client:
            yield "⚠️ Google Gemini API key is not configured. Please add your GEMINI_API_KEY in Settings -> Provider API Keys."
            return

        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        candidates = self._get_candidate_cascade(request.model)
        last_error = ""

        for idx, model_name in enumerate(candidates):
            try:
                if idx > 0:
                    print(f"[GeminiProvider] Streaming auto-cascading to fallback model '{model_name}'...")

                stream = await self.client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    stream=True
                )
                async for chunk in stream:
                    if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
                return
            except Exception as e:
                err_str = str(e)
                last_error = err_str
                print(f"[GeminiProvider] Streaming model '{model_name}' encountered: {err_str}")
                if self._is_retryable_error(err_str) and idx < len(candidates) - 1:
                    continue
                else:
                    yield f"\n\nGoogle Gemini API error: {last_error}"
                    return

    def supports_tools(self) -> bool:
        return True
