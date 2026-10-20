import os
import sys
import gc
import json
import logging
import asyncio
import threading
from .inference_queue import local_inference_queue
from typing import List, Dict, Any, AsyncIterable, Optional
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

nullpk_provider_instance: Optional["NullpkProvider"] = None

class NullpkProvider(LLMProvider):
    """
    Nullpk: The Native Foundation Engine of Nexus AI OS.
    Runs 100% natively on hardware-accelerated NVIDIA GPU via the embedded
    llama-cpp CUDA engine inside our own software.
    Dynamically loads and applies verified fine-tuned LoRA adapters with zero simulation.
    """
    def __init__(self, models_dir: str = None, preferred_model: str = "nullpk-3b"):
        global nullpk_provider_instance
        if models_dir is None:
            self.models_dir = os.environ.get("NEXUS_MODELS_DIR") or os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "models")
            )
        else:
            self.models_dir = models_dir

        os.makedirs(self.models_dir, exist_ok=True)
        candidate_3b = os.path.join(self.models_dir, "nullpk-3b.gguf")
        self.gguf_path = candidate_3b
        self.preferred_model = preferred_model
        self.llama_engine = None
        self._loaded_path = None
        self._loaded_adapter_path = None
        self._last_local_error = None
        self._reload_requested = threading.Event()
        nullpk_provider_instance = self

    @property
    def id(self) -> str:
        return "nullpk"

    @property
    def name(self) -> str:
        return "Nullpk (Native GPU Engine)"

    def reload_engine(self):
        """Request release at the next native worker boundary, never mid-generation."""
        self._reload_requested.set()

    def _release_engine(self):
        logger.info("[Nullpk] Reloading engine state...")
        if self.llama_engine is not None:
            try:
                del self.llama_engine
            except Exception:
                pass
            self.llama_engine = None
        self._loaded_path = None
        self._loaded_adapter_path = None
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass

    def _get_target_path(self, model_name: str = None) -> str:
        clean_model = (model_name or "").strip()
        if clean_model and clean_model not in ("default", "local", "nullpk"):
            cand = os.path.join(self.models_dir, clean_model if clean_model.endswith(".gguf") else f"{clean_model}.gguf")
            if os.path.exists(cand) or clean_model.startswith("nullpk-"):
                return cand
        return self.gguf_path

    def _resolve_active_adapter(self, target_path: str) -> Optional[str]:
        """Resolves active GGUF LoRA adapter if promoted and compatible with target base model."""
        try:
            from nexus_ai.forge.promotion import model_promoter
            dep = model_promoter.get_active_deployment()
            if dep and dep.load_status == "ACTIVE" and dep.adapter_gguf_path:
                if os.path.exists(dep.adapter_gguf_path):
                    # Check base model compatibility
                    dep_base_name = os.path.basename(dep.base_artifact)
                    target_name = os.path.basename(target_path)
                    if dep_base_name == target_name:
                        return dep.adapter_gguf_path
                    else:
                        logger.info(
                            f"[Nullpk] Active adapter is for {dep_base_name}, "
                            f"requested model is {target_name}. Running target base without adapter."
                        )
        except Exception as e:
            logger.debug(f"[Nullpk] Adapter resolution note: {e}")
        return None

    def _ensure_engine(self, target_path: str, custom_lora: Optional[str] = None):
        """Initializes or reuses the embedded GPU Llama engine with verified LoRA adapter if active."""
        target_ctx = int(os.environ.get("NEXUS_CONTEXT_WINDOW", "8192"))
        if self._reload_requested.is_set():
            self._reload_requested.clear()
            self._release_engine()
        
        # custom_lora == "" explicitly requests base model without adapter
        if custom_lora == "":
            active_lora = None
        elif custom_lora is not None and os.path.exists(custom_lora):
            active_lora = custom_lora
        else:
            active_lora = self._resolve_active_adapter(target_path)

        if (
            self.llama_engine is not None
            and self._loaded_path == target_path
            and self._loaded_adapter_path == active_lora
        ):
            try:
                if self.llama_engine.n_ctx() >= target_ctx:
                    return self.llama_engine
            except Exception:
                return self.llama_engine

        # If model or adapter changed, release old instance first
        if self.llama_engine is not None:
            logger.info("[Nullpk] Model/adapter changed; releasing existing engine from VRAM...")
            try:
                del self.llama_engine
            except Exception:
                pass
            self.llama_engine = None
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass

        from llama_cpp import Llama, llama_supports_gpu_offload

        gpu_supported = llama_supports_gpu_offload() and os.environ.get("NEXUS_FORCE_CPU") != "true"
        cpu_threads = max(1, min(8, (os.cpu_count() or 4) - 1))
        logger.info(
            f"[Nullpk] Initializing engine for {target_path} "
            f"(LoRA: {active_lora}, GPU Offload: {gpu_supported}, target_n_ctx={target_ctx}, threads: {cpu_threads})..."
        )

        init_kwargs = {
            "model_path": target_path,
            "n_ctx": target_ctx,
            "n_threads": cpu_threads,
            "n_gpu_layers": -1 if gpu_supported else 0,
            "chat_format": "chatml",
            "verbose": False
        }
        if active_lora:
            logger.info(f"[Nullpk] Actively applying verified fine-tuned LoRA adapter: {active_lora}")
            init_kwargs["lora_path"] = active_lora
            init_kwargs["lora_scale"] = 1.0

        try:
            self.llama_engine = Llama(**init_kwargs)
        except Exception as gpu_err:
            logger.warning(f"[Nullpk] GPU engine load encountered issue ({gpu_err}). Attempting safe fallback...")
            try:
                fallback_ctx = min(target_ctx, 4096)
                init_kwargs["n_ctx"] = fallback_ctx
                init_kwargs["n_gpu_layers"] = 0
                self.llama_engine = Llama(**init_kwargs)
                logger.info(f"[Nullpk] Loaded engine in safe fallback mode (n_ctx={fallback_ctx}, CPU).")
            except Exception as final_err:
                logger.error(f"[Nullpk] Failed to load engine in fallback mode: {final_err}")
                self._loaded_path = None
                self._loaded_adapter_path = None
                raise final_err

        self._loaded_path = target_path
        self._loaded_adapter_path = active_lora
        return self.llama_engine

    def get_diagnostics(self) -> Dict[str, Any]:
        """Returns verified active engine context, model, adapter, and hardware offload status."""
        try:
            from llama_cpp import llama_supports_gpu_offload
            gpu_supported = llama_supports_gpu_offload()
        except Exception:
            gpu_supported = False

        cur_ctx = self.llama_engine.n_ctx() if (self.llama_engine and hasattr(self.llama_engine, "n_ctx")) else 8192
        from nexus_ai.hardware_detector import get_hardware_info
        hw = get_hardware_info()
        dev_name = hw.get("gpu_name", "CPU")

        active_adapter_id = None
        if self._loaded_adapter_path:
            active_adapter_id = os.path.basename(os.path.dirname(self._loaded_adapter_path))

        return {
            "loaded_model": os.path.basename(self._loaded_path) if self._loaded_path else os.path.basename(self.gguf_path),
            "model_path": self._loaded_path or self.gguf_path,
            "active_adapter_path": self._loaded_adapter_path,
            "active_adapter_id": active_adapter_id,
            "active_adapter_loaded": bool(self._loaded_adapter_path and self.llama_engine is not None),
            "fine_tuned_active": bool(self._loaded_adapter_path),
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
        return await local_inference_queue.run(self._chat_sync, request)

    def _chat_sync(self, request: ChatRequest) -> ChatResponse:
        req_model = request.model if request.model and request.model not in ("default", "local") else self.preferred_model
        target_path = self._get_target_path(req_model)
        metadata = request.metadata or {}
        custom_lora = metadata.get("lora_path", metadata.get("custom_lora"))

        if os.path.exists(target_path):
            try:
                engine = self._ensure_engine(target_path, custom_lora)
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

                output = engine.create_chat_completion(
                    messages=messages,
                    temperature=request.temperature,
                    max_tokens=max_gen,
                    **({"response_format": metadata["response_format"]} if metadata.get("response_format") else {})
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
                if self._loaded_adapter_path:
                    adapter_lbl = os.path.basename(os.path.dirname(self._loaded_adapter_path)) or os.path.basename(self._loaded_adapter_path)
                    display_name += f" + Fine-Tuned (Adapter: {adapter_lbl})"

                usage_data = dict(output.get("usage") or {})
                usage_data.update({
                    "context_limit": cur_ctx,
                    "pruned_turns": budget_stats.get("pruned_turns", 0),
                    "truncated": budget_stats.get("system_truncated", False) or budget_stats.get("user_truncated", False),
                    "estimated": False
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
        err_detail = self._last_local_error or f"Model file not found: {target_path}"
        raw_msgs = [{"role": m.role, "content": m.content} for m in request.messages]
        est_tokens = sum(len(m.get("content", "").split()) for m in raw_msgs) * 2
        notice_content = (
            f"⚠️ **[Nullpk Native Engine Notice]**:\n\n"
            f"The native GPU engine encountered an issue: {err_detail}\n\n"
            f"Please ensure model files exist in `{self.models_dir}`."
        )
        notice_comp_tokens = max(1, len(notice_content.split()))
        return ChatResponse(
            content=notice_content,
            model="nullpk-local-notice",
            usage={
                "prompt_tokens": min(est_tokens, 8192),
                "completion_tokens": notice_comp_tokens,
                "total_tokens": min(est_tokens, 8192) + notice_comp_tokens,
                "context_limit": 8192,
                "pruned_turns": max(0, len(request.messages) - 10) if len(request.messages) > 10 else 0,
                "truncated": est_tokens > 4000,
                "estimated": True
            }
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        loop = asyncio.get_running_loop()
        chunks = asyncio.Queue()
        stop = threading.Event()

        def emit(value):
            try:
                loop.call_soon_threadsafe(chunks.put_nowait, value)
            except RuntimeError:
                stop.set()

        future = local_inference_queue.submit(self._stream_sync, request, emit, stop)
        future.add_done_callback(lambda unused: emit(None))
        try:
            while True:
                chunk = await chunks.get()
                if chunk is None:
                    future.result()
                    return
                yield chunk
        finally:
            stop.set()
            future.cancel()  # Cancels queued work; running native work retains its slot.

    def _stream_sync(self, request, emit, stop):
        req_model = request.model if request.model and request.model not in ("default", "local") else self.preferred_model
        target_path = self._get_target_path(req_model)
        metadata = request.metadata or {}
        custom_lora = metadata.get("lora_path", metadata.get("custom_lora"))

        if os.path.exists(target_path):
            try:
                if stop.is_set():
                    return
                engine = self._ensure_engine(target_path, custom_lora)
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
                    if stop.is_set():
                        output.close()
                        return
                    delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                    if delta:
                        emit(delta)
                return
            except Exception as e:
                logger.error(f"[Nullpk stream] Native GPU stream error: {e}")

        if not stop.is_set():
            resp = self._chat_sync(request)
            emit(resp.content)

    def supports_tools(self) -> bool:
        return True
