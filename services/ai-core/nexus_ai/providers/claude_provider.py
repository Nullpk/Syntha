import os
import shutil
import asyncio
from typing import List, Dict, Any, AsyncIterable
from .base import LLMProvider, ChatRequest, ChatResponse

class ClaudeProvider(LLMProvider):
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self.client = None
        if self.api_key:
            try:
                from anthropic import AsyncAnthropic
                self.client = AsyncAnthropic(api_key=self.api_key)
            except ImportError:
                self.client = None

    @property
    def id(self) -> str:
        return "claude"

    @property
    def name(self) -> str:
        return "Claude (Anthropic)"

    async def list_models(self) -> List[Dict[str, Any]]:
        return [
            {"id": "claude-3-7-sonnet-20250219", "name": "Claude 3.7 Sonnet (Hybrid Reasoning Flagship)", "provider": self.id},
            {"id": "claude-3-5-sonnet-20241022", "name": "Claude 3.5 Sonnet v2", "provider": self.id},
            {"id": "claude-3-5-haiku-20241022", "name": "Claude 3.5 Haiku (Fast)", "provider": self.id},
            {"id": "claude-3-opus-20240229", "name": "Claude 3 Opus", "provider": self.id},
        ]

    async def _call_claude_cli(self, prompt: str) -> str:
        """Fallback to local Claude CLI if installed and authenticated via subscription."""
        claude_bin = shutil.which("claude")
        if not claude_bin:
            raise FileNotFoundError("Claude CLI not found on system path.")
        
        proc = await asyncio.create_subprocess_exec(
            claude_bin, "-p", prompt,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode == 0:
            return stdout.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Claude CLI exited with code {proc.returncode}: {stderr.decode('utf-8', errors='replace')}")

    async def chat(self, request: ChatRequest) -> ChatResponse:
        system_content = ""
        user_messages = []
        for m in request.messages:
            if m.role == "system":
                system_content += f"{m.content}\n"
            else:
                user_messages.append({"role": m.role, "content": m.content})

        if not user_messages:
            user_messages.append({"role": "user", "content": "Hello"})

        model_name = request.model
        if not model_name or model_name in ("default", "nullpk", "openai"):
            model_name = "claude-3-7-sonnet-20250219"

        # 1. Try Official Anthropic API
        if self.client:
            try:
                params = {
                    "model": model_name,
                    "max_tokens": request.max_tokens or 4096,
                    "messages": user_messages,
                    "temperature": request.temperature,
                }
                if system_content.strip():
                    params["system"] = system_content.strip()

                response = await self.client.messages.create(**params)
                text_content = ""
                for block in response.content:
                    if getattr(block, "text", None):
                        text_content += block.text

                return ChatResponse(
                    content=text_content,
                    model=response.model,
                    usage={"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens} if response.usage else None
                )
            except Exception as e:
                print(f"[ClaudeProvider] API call failed: {e}. Trying CLI fallback...")

        # 2. Try Local Claude CLI Bridge
        if shutil.which("claude"):
            try:
                last_user_query = user_messages[-1]["content"] if user_messages else ""
                combined_prompt = f"{system_content}\nUser: {last_user_query}".strip()
                cli_output = await self._call_claude_cli(combined_prompt)
                return ChatResponse(
                    content=cli_output,
                    model="claude-cli-local",
                    usage=None
                )
            except Exception as e:
                print(f"[ClaudeProvider] CLI call failed: {e}")

        # 3. Demo Mock response if neither is configured
        last_msg = user_messages[-1]["content"] if user_messages else ""
        return ChatResponse(
            content=f"[Claude Teacher Simulated]: Solved query: '{last_msg}'. (Set ANTHROPIC_API_KEY or install 'claude' CLI in Settings to activate live responses).",
            model="mock-claude-3.5-sonnet",
            usage=None
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        # Simple streaming fallback
        resp = await self.chat(request)
        yield resp.content

    def supports_tools(self) -> bool:
        return True

