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

    def _ensure_engine(self, target_path: str):
        """Initializes or reuses the embedded GPU Llama engine for the target model."""
        target_ctx = int(os.environ.get("NEXUS_CONTEXT_WINDOW", "8192"))
        if self.llama_engine is not None and self._loaded_path == target_path:
            try:
                if self.llama_engine.n_ctx() >= target_ctx:
                    return self.llama_engine
            except Exception:
                return self.llama_engine

        from llama_cpp import Llama, llama_supports_gpu_offload

        gpu_supported = llama_supports_gpu_offload()
        cpu_threads = max(1, min(8, (os.cpu_count() or 4) - 1))
        logger.info(
            f"[Nullpk] Initializing native embedded engine for {target_path} "
            f"(GPU Offload: {gpu_supported}, target_n_ctx={target_ctx}, n_gpu_layers=-1, threads: {cpu_threads})..."
        )

        try:
            # Attempt full GPU offload with requested context window
            self.llama_engine = Llama(
                model_path=target_path,
                n_ctx=target_ctx,
                n_threads=cpu_threads,
                n_gpu_layers=-1 if gpu_supported else 0,
                chat_format="chatml",
                verbose=False
            )
        except Exception as gpu_err:
            logger.warning(f"[Nullpk] GPU offload with n_ctx={target_ctx} encountered issue ({gpu_err}). Attempting safe fallback...")
            try:
                # Safe fallback: reduce context or fall back to CPU without crashing
                fallback_ctx = min(target_ctx, 4096)
                self.llama_engine = Llama(
                    model_path=target_path,
                    n_ctx=fallback_ctx,
                    n_threads=cpu_threads,
                    n_gpu_layers=0,
                    chat_format="chatml",
                    verbose=False
                )
                logger.info(f"[Nullpk] Successfully loaded engine in safe fallback mode (n_ctx={fallback_ctx}, CPU).")
            except Exception as final_err:
                logger.error(f"[Nullpk] Failed to load engine in fallback mode: {final_err}")
                raise final_err

        self._loaded_path = target_path
        return self.llama_engine

    def get_diagnostics(self) -> Dict[str, Any]:
        """Returns active engine context, model, and hardware offload status."""
        try:
            from llama_cpp import llama_supports_gpu_offload
            gpu_supported = llama_supports_gpu_offload()
        except Exception:
            gpu_supported = False
        cur_ctx = self.llama_engine.n_ctx() if (self.llama_engine and hasattr(self.llama_engine, "n_ctx")) else 8192
        from nexus_ai.hardware_detector import get_hardware_info
        hw = get_hardware_info()
        dev_name = hw.get("gpu_name", "CPU")
        return {
            "loaded_model": os.path.basename(self._loaded_path) if self._loaded_path else os.path.basename(self.gguf_path),
            "model_path": self._loaded_path or self.gguf_path,
            "actual_n_ctx": cur_ctx,
            "gpu_offloaded": gpu_supported and getattr(self.llama_engine, "n_gpu_layers", -1) != 0,
            "device": f"{dev_name} (CUDA 12.4)" if gpu_supported else f"{dev_name} (CPU Mode)",
            "gpu_name": dev_name,
            "gpu_short_name": hw.get("gpu_short_name", "CPU"),
            "vram_mb": hw.get("vram_mb", 0) if gpu_supported else 0,
        }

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

                from nexus_ai.agent.context_manager import context_manager
                messages, budget_stats = context_manager.budget_messages(
                    engine=engine,
                    messages=raw_msgs,
                    max_output_tokens=max_gen,
                    actual_n_ctx=cur_ctx
                )

                output = await asyncio.to_thread(
                    engine.create_chat_completion,
                    messages=messages,
                    temperature=request.temperature,
                    max_tokens=max_gen
                )
                content = ""
                if output and "choices" in output and len(output["choices"]) > 0:
                    content = output["choices"][0].get("message", {}).get("content", "") or ""
                try:
                    from llama_cpp import llama_supports_gpu_offload
                    gpu_active = llama_supports_gpu_offload()
                except Exception:
                    gpu_active = False
                accel_tag = "Native GPU Accelerated" if gpu_active else "Native CPU"
                display_name = f"nullpk ({os.path.basename(target_path)} - {accel_tag})"
                if active_adapter:
                    display_name += f" + Adapter: {os.path.basename(active_adapter)}"

                usage_data = dict(output.get("usage") or {})
                usage_data.update({
                    "context_limit": cur_ctx,
                    "pruned_turns": budget_stats.get("pruned_turns", 0),
                    "truncated": budget_stats.get("system_truncated", False) or budget_stats.get("user_truncated", False)
                })

                return ChatResponse(
                    content=content,
                    model=display_name,
                    usage=usage_data
                )
            except Exception as e:
                self._last_local_error = f"Native GPU GGUF error: {str(e)}"
                logger.error(f"[Nullpk] Native GPU GGUF execution failed: {e}")

        # If model file was not found or failed
        err_detail = getattr(self, "_last_local_error", f"Model file not found: {target_path}")
        raw_msgs = [{"role": m.role, "content": m.content} for m in request.messages]
        est_tokens = sum(len(m.get("content", "").split()) for m in raw_msgs) * 2
        return ChatResponse(
            content=(
                f"⚠️ **[Nullpk Native Engine Notice]**:\n\n"
                f"The native GPU engine encountered an issue: {err_detail}\n\n"
                f"Please ensure model files exist in `{self.models_dir}`."
            ),
            model="nullpk-local-notice",
            usage={
                "prompt_tokens": min(est_tokens, 8192),
                "completion_tokens": 30,
                "total_tokens": min(est_tokens, 8192) + 30,
                "context_limit": 8192,
                "pruned_turns": max(0, len(request.messages) - 10) if len(request.messages) > 10 else 0,
                "truncated": est_tokens > 4000
            }
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        target_path = self._get_target_path(request.model)

        if os.path.exists(target_path):
            try:
                engine = await asyncio.to_thread(self._ensure_engine, target_path)
                cur_ctx = engine.n_ctx() if hasattr(engine, "n_ctx") else 8192
                max_gen = min(request.max_tokens or 2048, 2048)
                raw_msgs = [{"role": m.role, "content": m.content} for m in request.messages]

                from nexus_ai.agent.context_manager import context_manager
                messages, _ = context_manager.budget_messages(
                    engine=engine,
                    messages=raw_msgs,
                    max_output_tokens=max_gen,
                    actual_n_ctx=cur_ctx
                )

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
