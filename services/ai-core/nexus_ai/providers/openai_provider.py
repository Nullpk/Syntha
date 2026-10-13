import os
import json
import uuid
import httpx
from typing import List, Dict, Any, AsyncIterable
from openai import AsyncOpenAI
from .base import LLMProvider, ChatRequest, ChatResponse

class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str = None, base_url: str = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY") or os.getenv("CHATGPT_ACCESS_TOKEN")
        self.base_url = base_url
        
        # Detect if the provided key is a ChatGPT Plus Web session token (JWT starts with ey or long token)
        self.is_session_token = bool(self.api_key and (self.api_key.startswith("ey") or (len(self.api_key) > 80 and not self.api_key.startswith("sk-"))))
        
        # Initialize client with the key/token
        if self.api_key:
            self.client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
        else:
            self.client = None

    @property
    def id(self) -> str:
        return "openai"

    @property
    def name(self) -> str:
        return "OpenAI / ChatGPT Plus"

    async def list_models(self) -> List[Dict[str, Any]]:
        # Active ChatGPT lineup (GPT-6.1 Sol generation)
        chatgpt_active_lineup = [
            {"id": "gpt-6.1-sol", "name": "GPT-6.1 Sol (Default / Flagship)", "provider": self.id},
            {"id": "gpt-6-astra", "name": "GPT-6 Astra (Frontier Reasoning)", "provider": self.id},
            {"id": "gpt-6-sol", "name": "GPT-6 Sol (High Speed Multimodal)", "provider": self.id},
            {"id": "gpt-6-luna", "name": "GPT-6 Luna (Lightweight Efficient)", "provider": self.id},
            {"id": "gpt-5.6-sol", "name": "GPT-5.6 Sol", "provider": self.id},
            {"id": "gpt-5.6-terra", "name": "GPT-5.6 Terra", "provider": self.id},
            {"id": "gpt-5.6-luna", "name": "GPT-5.6 Luna", "provider": self.id},
            {"id": "o3-mini", "name": "o3-mini (High-Reasoning & Coding)", "provider": self.id},
            {"id": "o1", "name": "o1 (Reasoning)", "provider": self.id},
        ]
        
        if self.is_session_token:
            return [
                {"id": "auto", "name": "ChatGPT Plus (Auto Router)", "provider": self.id},
                *chatgpt_active_lineup
            ]
            
        if not self.client:
            return chatgpt_active_lineup
            
        try:
            models = await self.client.models.list()
            curated_ids = {m["id"] for m in chatgpt_active_lineup}
            extra_models = [
                {"id": m.id, "name": m.id, "provider": self.id}
                for m in models.data
                if m.id not in curated_ids and ("gpt" in m.id or "o1" in m.id or "o3" in m.id)
            ]
            return chatgpt_active_lineup + extra_models
        except Exception:
            return chatgpt_active_lineup

    async def _call_chatgpt_web(self, request: ChatRequest) -> str:
        """Invokes ChatGPT backend API directly using ChatGPT Plus session token."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/event-stream"
        }
        prompt = "\n".join([f"{m.role}: {m.content}" for m in request.messages])
        chosen_model = request.model if (request.model and request.model != "default") else "gpt-6.1-sol"
        payload = {
            "action": "next",
            "messages": [
                {
                    "id": str(uuid.uuid4()),
                    "author": {"role": "user"},
                    "content": {"content_type": "text", "parts": [prompt]}
                }
            ],
            "parent_message_id": str(uuid.uuid4()),
            "model": chosen_model,
            "history_and_training_disabled": True
        }
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post("https://chatgpt.com/backend-api/conversation", headers=headers, json=payload)
                if resp.status_code == 403:
                    return (
                        "⚠️ **ChatGPT Plus Web Session Notice (Cloudflare 403)**:\n\n"
                        "OpenAI's Cloudflare firewall blocked this automated web request. Because ChatGPT Plus is designed for web browsers, Cloudflare requires interactive browser verification.\n\n"
                        "**Immediate Recommended Solutions:**\n"
                        "1. **Switch to Nullpk** (in the chat bar bottom right) — Runs 100% locally and offline on your PC with zero keys or internet needed!\n"
                        "2. **Use Google Gemini** — Google offers a completely free tier API key with zero credit card required.\n"
                        "3. **Use an official OpenAI API key** (`sk-...`)."
                    )
                if resp.status_code != 200:
                    return f"⚠️ ChatGPT Web returned status {resp.status_code}: {resp.text[:180]}"
                
                full_text = ""
                for line in resp.text.split("\n"):
                    if line.startswith("data: ") and line.strip() != "data: [DONE]":
                        try:
                            data = json.loads(line[6:])
                            parts = data.get("message", {}).get("content", {}).get("parts", [])
                            if parts and isinstance(parts[0], str):
                                full_text = parts[0]
                        except Exception:
                            pass
                return full_text or "Response received from ChatGPT Plus."
        except Exception as e:
            return f"⚠️ Connection error to ChatGPT Web: {str(e)}"

    async def chat(self, request: ChatRequest) -> ChatResponse:
        model_name = request.model if (request.model and request.model not in ("default", "nullpk", "openai")) else "gpt-6.1-sol"
        is_reasoning_model = any(k in model_name for k in ["o1", "o3", "o3-mini", "astra"])

        if not self.api_key:
            import asyncio
            await asyncio.sleep(1)
            last_msg = request.messages[-1].content if request.messages else ""
            return ChatResponse(
                content=f"[DEMO MODE]: I received: '{last_msg}'. (Configure OPENAI_API_KEY or your ChatGPT Plus session token to activate actual LLM responses.)",
                model=model_name,
                usage=None
            )

        # 1. First attempt: standard OpenAI endpoint (Audience is https://api.openai.com/v1)
        if self.client:
            try:
                kwargs: Dict[str, Any] = {
                    "model": model_name if not is_reasoning_model else "gpt-4o",
                    "messages": [{"role": m.role, "content": m.content} for m in request.messages],
                }
                if is_reasoning_model:
                    if request.max_tokens:
                        kwargs["max_completion_tokens"] = request.max_tokens
                else:
                    if request.temperature is not None:
                        kwargs["temperature"] = request.temperature
                    if request.max_tokens:
                        kwargs["max_tokens"] = request.max_tokens

                response = await self.client.chat.completions.create(**kwargs, stream=False)
                return ChatResponse(
                    content=response.choices[0].message.content or "",
                    model=response.model,
                    usage=response.usage.dict() if response.usage else None
                )
            except Exception as api_err:
                # If API endpoint rejected the web token, fall through to web endpoint
                print(f"[OpenAIProvider] API call failed ({api_err}), falling back to web conversation endpoint...")

        # 2. Second attempt: ChatGPT Web conversation backend
        if self.is_session_token:
            content = await self._call_chatgpt_web(request)
            return ChatResponse(
                content=content,
                model=f"{model_name} (ChatGPT Plus)",
                usage=None
            )

        return ChatResponse(content="Error: Could not reach OpenAI or ChatGPT Plus.", model="error")

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        model_name = request.model if (request.model and request.model not in ("default", "nullpk", "openai")) else "gpt-6.1-sol"
        is_reasoning_model = any(k in model_name for k in ["o1", "o3", "o3-mini", "astra"])

        if self.is_session_token:
            content = await self._call_chatgpt_web(request)
            yield content
            return

        if not self.client:
            raise ValueError("OpenAI API key or ChatGPT Plus session token not configured")
            
        kwargs: Dict[str, Any] = {
            "model": model_name,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
        }
        
        if is_reasoning_model:
            if request.max_tokens:
                kwargs["max_completion_tokens"] = request.max_tokens
        else:
            if request.temperature is not None:
                kwargs["temperature"] = request.temperature
            if request.max_tokens:
                kwargs["max_tokens"] = request.max_tokens

        stream = await self.client.chat.completions.create(**kwargs, stream=True)
        
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def supports_tools(self) -> bool:
        return True
