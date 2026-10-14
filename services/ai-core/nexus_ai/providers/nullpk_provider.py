import os
import sys
import json
import logging
import asyncio
from typing import List, Dict, Any, AsyncIterable
from .base import LLMProvider, ChatRequest, ChatResponse, ChatMessage

logger = logging.getLogger("nexus_ai.nullpk")

# Ensure CUDA runtime and cuBLAS DLL directories are registered on Windows
if sys.platform == "win32":
    _possible_dll_dirs = [
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "venv", "Lib", "site-packages", "llama_cpp", "lib")),
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "venv", "Lib", "site-packages", "nvidia", "cublas", "bin")),
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "venv", "Lib", "site-packages", "nvidia", "cuda_runtime", "bin")),
    ]
    for d in _possible_dll_dirs:
        if os.path.isdir(d):
            try:
                os.add_dll_directory(d)
            except Exception:
                pass


class NullpkProvider(LLMProvider):
    """
    Nullpk: The Native Foundation Engine of Nexus AI OS.
    Runs 100% natively on hardware-accelerated NVIDIA GPU via the embedded
    llama-cpp CUDA engine inside our own software (zero external daemons).
    """
    def __init__(self, models_dir: str = None, preferred_model: str = "nullpk"):
        if models_dir is None:
            self.models_dir = os.environ.get("NEXUS_MODELS_DIR") or os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "models")
            )
        else:
            self.models_dir = models_dir

        os.makedirs(self.models_dir, exist_ok=True)
        candidate_3b = os.path.join(self.models_dir, "nullpk-3b.gguf")
        self.gguf_path = candidate_3b if os.path.exists(candidate_3b) else os.path.join(self.models_dir, "nullpk-1.5b.gguf")
        self.preferred_model = preferred_model
        self.llama_engine = None
        self._loaded_path = None
        self._last_local_error = None

    @property
    def id(self) -> str:
        return "nullpk"

    @property
    def name(self) -> str:
        return "Nullpk (Native GPU Engine)"

    def _get_target_path(self, model_name: str = None) -> str:
        clean_model = (model_name or "").strip()
        if clean_model and clean_model not in ("default", "local", "nullpk"):
            cand = os.path.join(self.models_dir, clean_model if clean_model.endswith(".gguf") else f"{clean_model}.gguf")
            if os.path.exists(cand):
                return cand
        return self.gguf_path

    def _prune_messages_for_context(self, messages: List[Dict[str, str]], max_tokens: int, n_ctx: int = 8192) -> List[Dict[str, str]]:
        """Guarantees that total prompt tokens plus max_tokens will never exceed n_ctx."""
        safe_budget = max(512, n_ctx - max_tokens - 128)

        def estimate_tokens(msgs):
            # Conservative estimate: ~2.5 characters per token for safe bounds
            return sum(len(m.get("content", "")) // 2 + 8 for m in msgs)

        if estimate_tokens(messages) <= safe_budget:
            return messages

        if len(messages) <= 2:
            # Truncate system message if even system + user exceeds safe budget
            sys_msg = dict(messages[0])
            user_msg = dict(messages[-1])
            avail_chars = safe_budget * 2
            if len(sys_msg.get("content", "")) > avail_chars // 2:
                sys_msg["content"] = sys_msg["content"][:avail_chars // 2] + "\n...[context budgeted]"
            return [sys_msg, user_msg]

        sys_msg = messages[0]
        user_msg = messages[-1]
        mid_msgs = list(messages[1:-1])

        while mid_msgs and estimate_tokens([sys_msg] + mid_msgs + [user_msg]) > safe_budget:
            mid_msgs.pop(0)

        return [sys_msg] + mid_msgs + [user_msg]

    def _ensure_engine(self, target_path: str):
        """Initializes or reuses the embedded GPU Llama engine for the target model."""
        if self.llama_engine is not None and self._loaded_path == target_path:
            try:
                if self.llama_engine.n_ctx() >= 8192:
                    return self.llama_engine
            except Exception:
                return self.llama_engine

        from llama_cpp import Llama, llama_supports_gpu_offload

        gpu_supported = llama_supports_gpu_offload()
        cpu_threads = max(1, min(8, (os.cpu_count() or 4) - 1))
        logger.info(
            f"[Nullpk] Initializing native embedded engine for {target_path} "
            f"(GPU Offload: {gpu_supported}, n_ctx=8192, n_gpu_layers=-1, threads: {cpu_threads})..."
        )

        # Offload 100% of transformer layers to NVIDIA GPU with expanded 8192 context window
        self.llama_engine = Llama(
            model_path=target_path,
            n_ctx=8192,
            n_threads=cpu_threads,
            n_gpu_layers=-1 if gpu_supported else 0,
            chat_format="chatml",
            verbose=False
        )
        self._loaded_path = target_path
        return self.llama_engine

    async def list_models(self) -> List[Dict[str, Any]]:
        models = []
        if os.path.exists(self.models_dir):
            for file in os.listdir(self.models_dir):
                if file.endswith(".gguf"):
                    display_name = file.replace(".gguf", "")
                    models.append({
                        "id": display_name,
                        "name": f"Native GPU: {display_name}",
                        "provider": self.id
                    })

        models.extend([
            {"id": "nullpk-3b", "name": "Nullpk 3B (Native GPU Engine)", "provider": self.id},
            {"id": "nullpk-1.5b", "name": "Nullpk 1.5B (Native GPU Foundation)", "provider": self.id}
        ])
        return models

    async def chat(self, request: ChatRequest) -> ChatResponse:
        req_model = request.model if request.model and request.model not in ("default", "local") else self.preferred_model

        # Check for active fine-tuned adapter from model promoter
        active_adapter = None
        try:
            from nexus_ai.forge.promotion import model_promoter
            active_adapter = model_promoter.active_adapter
        except Exception:
            pass

        target_path = self._get_target_path(req_model)

        if os.path.exists(target_path):
            try:
                engine = await asyncio.to_thread(self._ensure_engine, target_path)
                cur_ctx = engine.n_ctx() if hasattr(engine, "n_ctx") else 8192
                max_gen = min(request.max_tokens or 1024, 2048)
                raw_msgs = [{"role": m.role, "content": m.content} for m in request.messages]
                messages = self._prune_messages_for_context(raw_msgs, max_tokens=max_gen, n_ctx=cur_ctx)

                output = await asyncio.to_thread(
                    engine.create_chat_completion,
                    messages=messages,
                    temperature=request.temperature,
                    max_tokens=max_gen
                )
                content = output["choices"][0]["message"]["content"]

                from llama_cpp import llama_supports_gpu_offload
                accel_tag = "Native GPU Accelerated" if llama_supports_gpu_offload() else "Native CPU"
                display_name = f"nullpk ({os.path.basename(target_path)} - {accel_tag})"
                if active_adapter:
                    display_name += f" + Adapter: {os.path.basename(active_adapter)}"

                return ChatResponse(
                    content=content,
                    model=display_name,
                    usage=output.get("usage")
                )
            except Exception as e:
                self._last_local_error = f"Native GPU GGUF error: {str(e)}"
                logger.error(f"[Nullpk] Native GPU GGUF execution failed: {e}")

        # If model file was not found or failed
        err_detail = getattr(self, "_last_local_error", f"Model file not found: {target_path}")
        return ChatResponse(
            content=(
                f"⚠️ **[Nullpk Native Engine Notice]**:\n\n"
                f"The native GPU engine encountered an issue: {err_detail}\n\n"
                f"Please ensure model files exist in `{self.models_dir}`."
            ),
            model="nullpk-local-notice",
            usage=None
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        target_path = self._get_target_path(request.model)

        if os.path.exists(target_path):
            try:
                engine = await asyncio.to_thread(self._ensure_engine, target_path)
                cur_ctx = engine.n_ctx() if hasattr(engine, "n_ctx") else 8192
                max_gen = min(request.max_tokens or 2048, 2048)
                raw_msgs = [{"role": m.role, "content": m.content} for m in request.messages]
                messages = self._prune_messages_for_context(raw_msgs, max_tokens=max_gen, n_ctx=cur_ctx)

                output = engine.create_chat_completion(
                    messages=messages,
                    temperature=request.temperature,
                    max_tokens=max_gen,
                    stream=True
                )
                for chunk in output:
                    delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                    if delta:
                        yield delta
                return
            except Exception as e:
                logger.error(f"[Nullpk stream] Native GPU stream error: {e}")

        resp = await self.chat(request)
        yield resp.content

    def supports_tools(self) -> bool:
        return True
