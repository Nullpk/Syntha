"""
OpenAI-Compatible Bridge for Nexus AI Core.
Provides standardized request normalization, structured tool-call extraction,
validation, streaming Server-Sent Events (SSE), and truthful model catalog reporting
for OpenCode and external coding agent execution engines.
"""

import os
import re
import json
import time
import uuid
import logging
from typing import List, Dict, Any, Optional, Tuple, Union, AsyncGenerator
from pydantic import BaseModel, Field
from nexus_ai.providers.base import ChatMessage, ChatRequest, ChatResponse
from nexus_ai.providers.exceptions import (
    ModelInferenceError,
    ModelNotFoundError,
    ModelLoadFailedError,
    ModelUnavailableError,
    InferenceFailedError,
    ContextLimitExceededError,
    UnsupportedCapabilityError,
    GpuOutOfMemoryError,
)

logger = logging.getLogger("nexus.openai_bridge")


class OpenAIToolFunction(BaseModel):
    name: str
    description: Optional[str] = ""
    parameters: Optional[Dict[str, Any]] = None


class OpenAITool(BaseModel):
    type: str = "function"
    function: OpenAIToolFunction


class OpenAIChatMessage(BaseModel):
    role: str
    content: Optional[Any] = None
    name: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None


class OpenAIChatCompletionRequest(BaseModel):
    model: str = "nullpk-3b"
    messages: List[OpenAIChatMessage]
    temperature: Optional[float] = 0.7
    max_tokens: Optional[int] = 1024
    stream: Optional[bool] = False
    tools: Optional[List[Dict[str, Any]]] = None
    tool_choice: Optional[Any] = None
    response_format: Optional[Dict[str, Any]] = None
    stop: Optional[Union[str, List[str]]] = None


class OpenAIBridge:
    """Normalizes OpenAI API calls into native Nullpk requests and formats responses."""

    @staticmethod
    def extract_authorized_tools(tools: Optional[List[Dict[str, Any]]]) -> Dict[str, Dict[str, Any]]:
        """Maps authorized tool names to their function definition schema."""
        if not tools:
            return {}
        authorized = {}
        for t in tools:
            fn = t.get("function") if isinstance(t, dict) else getattr(t, "function", None)
            if fn:
                name = fn.get("name") if isinstance(fn, dict) else getattr(fn, "name", None)
                if name:
                    authorized[name] = fn if isinstance(fn, dict) else fn.model_dump()
        return authorized

    @classmethod
    def format_system_tool_instructions(cls, tools: List[Dict[str, Any]]) -> str:
        """Constructs unambiguous Qwen-compatible tool definitions in XML blocks."""
        tool_defs = []
        for t in tools:
            fn = t.get("function") if isinstance(t, dict) else getattr(t, "function", None)
            if fn:
                fn_dict = fn if isinstance(fn, dict) else (fn.model_dump() if hasattr(fn, "model_dump") else fn)
                tool_defs.append(json.dumps({
                    "name": fn_dict.get("name"),
                    "description": fn_dict.get("description", ""),
                    "parameters": fn_dict.get("parameters", {})
                }))
        
        tools_str = "\n".join(tool_defs)
        return (
            "# Available Tools\n"
            f"<tools>\n{tools_str}\n</tools>\n\n"
            "# Tool Calling Rules\n"
            "When you need to read, edit, write, or execute tests or commands, "
            "you MUST output a tool call using this exact XML block:\n"
            "<tool_call>\n"
            "{\"name\": \"<tool_name>\", \"arguments\": {<arguments_json>}}\n"
            "</tool_call>\n"
            "Only call tools listed in <tools>. Do not invent unauthorized tools.\n"
        )

    @classmethod
    def normalize_messages(
        cls,
        messages: List[OpenAIChatMessage],
        tools: Optional[List[Dict[str, Any]]] = None
    ) -> List[ChatMessage]:
        """
        Translates OpenAI message turns (system, user, assistant, tool) into clean
        messages for the Nullpk engine, injecting tool instructions and linking tool outputs.
        """
        native_messages: List[ChatMessage] = []
        has_system = False
        tool_instructions = cls.format_system_tool_instructions(tools) if tools else ""

        for m in messages:
            role = m.role.lower()
            content = m.content or ""
            if isinstance(content, list):
                # Flatten multi-part text elements
                parts = []
                for p in content:
                    if isinstance(p, dict) and p.get("type") == "text":
                        parts.append(p.get("text", ""))
                    elif isinstance(p, str):
                        parts.append(p)
                content = "\n".join(parts)

            if role == "system":
                has_system = True
                if tool_instructions:
                    content = f"{tool_instructions}\n\n{content}"
                native_messages.append(ChatMessage(role="system", content=content))

            elif role == "user":
                native_messages.append(ChatMessage(role="user", content=str(content)))

            elif role == "assistant":
                # If assistant previously made tool_calls, reconstruct XML representation
                if m.tool_calls:
                    tc_parts = []
                    for tc in m.tool_calls:
                        fn = tc.get("function", {})
                        name = fn.get("name", "")
                        args_raw = fn.get("arguments", "{}")
                        try:
                            args_obj = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
                        except Exception:
                            args_obj = {"raw": args_raw}
                        tc_payload = {"name": name, "arguments": args_obj}
                        tc_parts.append(f"<tool_call>\n{json.dumps(tc_payload)}\n</tool_call>")
                    asst_body = content + ("\n" if content else "") + "\n".join(tc_parts)
                    native_messages.append(ChatMessage(role="assistant", content=asst_body))
                else:
                    native_messages.append(ChatMessage(role="assistant", content=str(content)))

            elif role == "tool":
                # Link tool output to previous invocation
                tool_id = m.tool_call_id or ""
                tool_name = m.name or "tool"
                tool_body = f"<tool_response id=\"{tool_id}\" name=\"{tool_name}\">\n{content}\n</tool_response>"
                native_messages.append(ChatMessage(role="user", content=tool_body))

            else:
                native_messages.append(ChatMessage(role="user", content=str(content)))

        # If tools provided but no system prompt was present, prepend system instruction
        if tools and not has_system:
            native_messages.insert(0, ChatMessage(
                role="system",
                content=f"You are a helpful coding assistant.\n\n{tool_instructions}"
            ))

        return native_messages

    @classmethod
    def parse_tool_calls(
        cls,
        raw_text: str,
        authorized_tools: Dict[str, Dict[str, Any]]
    ) -> Tuple[Optional[List[Dict[str, Any]]], str]:
        """
        Extracts, normalizes, and validates tool calls from assistant text.
        Returns (tool_calls, cleaned_text). If no tool calls found, returns (None, raw_text).
        """
        tool_calls: List[Dict[str, Any]] = []
        cleaned_text = raw_text

        # 1. Match XML tags <tool_call>...</tool_call>
        xml_matches = re.findall(r"<tool_call>(.*?)</tool_call>", raw_text, re.DOTALL)
        for block in xml_matches:
            block_str = block.strip()
            parsed = cls._try_parse_tool_json(block_str)
            if parsed and parsed.get("name") in authorized_tools:
                tc = cls._build_tool_call_dict(parsed)
                tool_calls.append(tc)
                cleaned_text = cleaned_text.replace(f"<tool_call>{block}</tool_call>", "").strip()

        # 2. If no XML matches found, check if entire text is a raw JSON tool call
        if not tool_calls and raw_text.strip().startswith("{") and raw_text.strip().endswith("}"):
            parsed = cls._try_parse_tool_json(raw_text.strip())
            if parsed and (parsed.get("name") in authorized_tools or parsed.get("tool_name") in authorized_tools):
                tc = cls._build_tool_call_dict(parsed)
                tool_calls.append(tc)
                cleaned_text = ""

        # 3. Check for markdown code blocks ```json ... ```
        if not tool_calls:
            code_matches = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, re.DOTALL)
            for block in code_matches:
                parsed = cls._try_parse_tool_json(block.strip())
                if parsed and (parsed.get("name") in authorized_tools or parsed.get("tool_name") in authorized_tools):
                    tc = cls._build_tool_call_dict(parsed)
                    tool_calls.append(tc)
                    cleaned_text = cleaned_text.replace(block, "").replace("```json", "").replace("```", "").strip()

        if tool_calls:
            return tool_calls, cleaned_text if cleaned_text else None
        return None, raw_text

    @staticmethod
    def _try_parse_tool_json(text: str) -> Optional[Dict[str, Any]]:
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                return data
        except Exception:
            # Bounded repair: attempt escaping common JSON issues
            try:
                fixed = text.replace("'", '"')
                data = json.loads(fixed)
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return None

    @staticmethod
    def _build_tool_call_dict(parsed: Dict[str, Any]) -> Dict[str, Any]:
        call_id = f"call_{uuid.uuid4().hex[:12]}"
        name = parsed.get("name") or parsed.get("tool_name") or parsed.get("tool") or ""
        args = parsed.get("arguments") or parsed.get("args") or parsed.get("parameters") or {}
        args_str = json.dumps(args) if isinstance(args, (dict, list)) else str(args)
        return {
            "id": call_id,
            "type": "function",
            "function": {
                "name": name,
                "arguments": args_str
            }
        }

    @classmethod
    def format_chat_completion_response(
        cls,
        model_name: str,
        content: Optional[str],
        tool_calls: Optional[List[Dict[str, Any]]],
        usage: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Builds standard OpenAI ChatCompletion payload."""
        finish_reason = "tool_calls" if tool_calls else "stop"
        created_ts = int(time.time())
        call_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"

        message_dict: Dict[str, Any] = {
            "role": "assistant",
            "content": content
        }
        if tool_calls:
            message_dict["tool_calls"] = tool_calls

        return {
            "id": call_id,
            "object": "chat.completion",
            "created": created_ts,
            "model": model_name,
            "choices": [
                {
                    "index": 0,
                    "message": message_dict,
                    "finish_reason": finish_reason
                }
            ],
            "usage": usage or {
                "prompt_tokens": -1,
                "completion_tokens": -1,
                "total_tokens": -1
            }
        }

    @classmethod
    async def generate_sse_stream(
        cls,
        model_name: str,
        content_stream: Any,
        tools: Optional[List[Dict[str, Any]]] = None
    ) -> AsyncGenerator[str, None]:
        """
        Yields Server-Sent Events formatted chunks for stream=true requests.
        Handles both normal text streaming and tool call streaming.
        """
        call_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"
        created_ts = int(time.time())
        authorized_tools = cls.extract_authorized_tools(tools)

        # 1. First chunk establishing role
        first_chunk = {
            "id": call_id,
            "object": "chat.completion.chunk",
            "created": created_ts,
            "model": model_name,
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant"},
                    "finish_reason": None
                }
            ]
        }
        yield f"data: {json.dumps(first_chunk)}\n\n"

        accumulated = ""
        try:
            async for chunk in content_stream:
                accumulated += chunk
                # If no tools configured, stream incremental text deltas immediately
                if not tools:
                    delta_chunk = {
                        "id": call_id,
                        "object": "chat.completion.chunk",
                        "created": created_ts,
                        "model": model_name,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"content": chunk},
                                "finish_reason": None
                            }
                        ]
                    }
                    yield f"data: {json.dumps(delta_chunk)}\n\n"

            # Check if accumulated text contains tool calls
            tool_calls, clean_text = (None, accumulated)
            if tools:
                tool_calls, clean_text = cls.parse_tool_calls(accumulated, authorized_tools)

            if tool_calls:
                for idx, tc in enumerate(tool_calls):
                    tc_delta = {
                        "id": call_id,
                        "object": "chat.completion.chunk",
                        "created": created_ts,
                        "model": model_name,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {
                                    "tool_calls": [
                                        {
                                            "index": idx,
                                            "id": tc["id"],
                                            "type": "function",
                                            "function": tc["function"]
                                        }
                                    ]
                                },
                                "finish_reason": None
                            }
                        ]
                    }
                    yield f"data: {json.dumps(tc_delta)}\n\n"

                final_chunk = {
                    "id": call_id,
                    "object": "chat.completion.chunk",
                    "created": created_ts,
                    "model": model_name,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {},
                            "finish_reason": "tool_calls"
                        }
                    ]
                }
                yield f"data: {json.dumps(final_chunk)}\n\n"
            else:
                # If tools were configured but model output text instead of a tool call, emit text
                if tools and clean_text:
                    flush_chunk = {
                        "id": call_id,
                        "object": "chat.completion.chunk",
                        "created": created_ts,
                        "model": model_name,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"content": clean_text},
                                "finish_reason": None
                            }
                        ]
                    }
                    yield f"data: {json.dumps(flush_chunk)}\n\n"

                final_chunk = {
                    "id": call_id,
                    "object": "chat.completion.chunk",
                    "created": created_ts,
                    "model": model_name,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {},
                            "finish_reason": "stop"
                        }
                    ]
                }
                yield f"data: {json.dumps(final_chunk)}\n\n"

        except Exception as e:
            logger.error(f"[OpenAI Bridge] Stream generation exception: {e}")
            err_chunk = {
                "id": call_id,
                "object": "chat.completion.chunk",
                "created": created_ts,
                "model": model_name,
                "error": {
                    "message": str(e),
                    "type": "inference_error"
                }
            }
            yield f"data: {json.dumps(err_chunk)}\n\n"
        finally:
            yield "data: [DONE]\n\n"
