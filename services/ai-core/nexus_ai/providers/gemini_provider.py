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
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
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
            {"id": "gemini-3.8-flash", "name": "Gemini 3.8 Flash (High Speed & Code Reasoning)", "provider": self.id},
            {"id": "gemini-4-argon", "name": "Gemini 4 Argon (Frontier Teacher Intelligence)", "provider": self.id},
            {"id": "gemini-flash-latest", "name": "Gemini Flash Latest", "provider": self.id},
            {"id": "gemini-pro-latest", "name": "Gemini Pro Latest", "provider": self.id},
            {"id": "gemini-3.5-flash-lite", "name": "Gemini 3.5 Flash Lite", "provider": self.id},
        ]

    def _clean_model_name(self, model: str) -> str:
        if not model or model in ("default", "nullpk", "openai", "claude", "gemini", "mock-gpt"):
            return "gemini-3.8-flash"
        if model.startswith("gpt-"):
            return "gemini-3.8-flash"
        return model

    async def chat(self, request: ChatRequest) -> ChatResponse:
        if not self.client:
            return ChatResponse(
                content="⚠️ Google Gemini API key is not configured. Please add your GEMINI_API_KEY in Settings -> Provider API Keys.",
                model="error"
            )

        model_name = self._clean_model_name(request.model)
        messages = [{"role": m.role, "content": m.content} for m in request.messages]

        try:
            response = await self.client.chat.completions.create(
                model=model_name,
                messages=messages,
                stream=False
            )
            clean_usage = None
            if response.usage:
                clean_usage = {
                    "prompt_tokens": getattr(response.usage, "prompt_tokens", 0) or 0,
                    "completion_tokens": getattr(response.usage, "completion_tokens", 0) or 0,
                    "total_tokens": getattr(response.usage, "total_tokens", 0) or 0,
                }
            return ChatResponse(
                content=response.choices[0].message.content or "",
                model=response.model or model_name,
                usage=clean_usage
            )
        except Exception as e:
            err_str = str(e)
            print(f"[GeminiProvider] Primary model '{model_name}' encountered: {err_str}")

            # Auto-fallback: if gemini-4-argon or another model hit quota 429, fall back to gemini-3.8-flash
            if ("429" in err_str or "quota" in err_str.lower() or "404" in err_str) and model_name != "gemini-3.8-flash":
                try:
                    print("[GeminiProvider] Auto-falling back to gemini-3.8-flash...")
                    fallback_resp = await self.client.chat.completions.create(
                        model="gemini-3.8-flash",
                        messages=messages,
                        stream=False
                    )
                    fb_usage = None
                    if fallback_resp.usage:
                        fb_usage = {
                            "prompt_tokens": getattr(fallback_resp.usage, "prompt_tokens", 0) or 0,
                            "completion_tokens": getattr(fallback_resp.usage, "completion_tokens", 0) or 0,
                            "total_tokens": getattr(fallback_resp.usage, "total_tokens", 0) or 0,
                        }
                    return ChatResponse(
                        content=fallback_resp.choices[0].message.content or "",
                        model=f"{fallback_resp.model or 'gemini-3.8-flash'} (Fallback)",
                        usage=fb_usage
                    )
                except Exception as fb_err:
                    print(f"[GeminiProvider] Fallback also failed: {fb_err}")
                    return ChatResponse(
                        content=f"Google Gemini API error: {fb_err}",
                        model="error"
                    )

            return ChatResponse(
                content=f"Google Gemini API error: {err_str}",
                model="error"
            )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        if not self.client:
            yield "⚠️ Google Gemini API key is not configured. Please add your GEMINI_API_KEY in Settings -> Provider API Keys."
            return

        model_name = self._clean_model_name(request.model)
        messages = [{"role": m.role, "content": m.content} for m in request.messages]

        try:
            stream = await self.client.chat.completions.create(
                model=model_name,
                messages=messages,
                stream=True
            )
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            err_str = str(e)
            print(f"[GeminiProvider] Streaming encountered: {err_str}")
            # Try fallback on 429
            if ("429" in err_str or "quota" in err_str.lower() or "404" in err_str) and model_name != "gemini-3.8-flash":
                try:
                    fb_stream = await self.client.chat.completions.create(
                        model="gemini-3.8-flash",
                        messages=messages,
                        stream=True
                    )
                    async for chunk in fb_stream:
                        if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                            yield chunk.choices[0].delta.content
                    return
                except Exception as fb_err:
                    yield f"\n\nGoogle Gemini API error: {fb_err}"
                    return
            yield f"\n\nGoogle Gemini API error: {err_str}"

    def supports_tools(self) -> bool:
        return True
