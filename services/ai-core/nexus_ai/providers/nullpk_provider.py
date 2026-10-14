import os
import json
import httpx
from typing import List, Dict, Any, AsyncIterable
from openai import AsyncOpenAI
from .base import LLMProvider, ChatRequest, ChatResponse, ChatMessage

class NullpkProvider(LLMProvider):
    """
    Nullpk: The Native Foundation Engine of Nexus AI OS.
    Supports 100% Standalone Embedded GGUF execution (zero external daemons),
    local daemon discovery (Ollama), and autonomous Teacher distillation.
    """
    def __init__(self, models_dir: str = None, preferred_model: str = "nullpk"):
        if models_dir is None:
            self.models_dir = os.environ.get("NEXUS_MODELS_DIR") or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models"))
        else:
            self.models_dir = models_dir
            
        os.makedirs(self.models_dir, exist_ok=True)
        candidate_3b = os.path.join(self.models_dir, "nullpk-3b.gguf")
        self.gguf_path = candidate_3b if os.path.exists(candidate_3b) else os.path.join(self.models_dir, "nullpk-1.5b.gguf")
        self.preferred_model = preferred_model
        self.llama_engine = None
        self.ollama_url = "http://localhost:11434/v1"

    @property
    def id(self) -> str:
        return "nullpk"

    @property
    def name(self) -> str:
        return "Nullpk (Local Engine)"

    async def _is_ollama_alive(self) -> bool:
        """Check if local Ollama runtime is reachable."""
        try:
            async with httpx.AsyncClient(timeout=1.0) as http:
                res = await http.get("http://localhost:11434/api/tags")
                return res.status_code == 200
        except Exception:
            return False

    async def list_models(self) -> List[Dict[str, Any]]:
        models = []
        # 1. Discover all standalone .gguf files in models folder
        if os.path.exists(self.models_dir):
            for file in os.listdir(self.models_dir):
                if file.endswith(".gguf"):
                    display_name = file.replace(".gguf", "")
                    models.append({
                        "id": display_name,
                        "name": f"Standalone: {display_name}",
                        "provider": self.id
                    })
        
        # 2. Add default Nullpk profiles
        models.extend([
            {"id": "nullpk-1.5b", "name": "Nullpk 1.5B (Local Foundation)", "provider": self.id},
            {"id": "nullpk-3b", "name": "Nullpk 3B (Multimodal Coder)", "provider": self.id}
        ])

        # 3. Discover all models from local Ollama if running
        if await self._is_ollama_alive():
            try:
                local_models = await self.client.models.list()
                for m in local_models.data:
                    models.append({"id": m.id, "name": f"Ollama: {m.id}", "provider": self.id})
            except Exception:
                pass
        return models

    async def chat(self, request: ChatRequest) -> ChatResponse:
        # Resolve model ID to request
        req_model = request.model if request.model and request.model not in ("default", "local") else self.preferred_model


        # Check for active fine-tuned adapter from model promoter
        active_adapter = None
        try:
            from nexus_ai.forge.promotion import model_promoter
            active_adapter = model_promoter.active_adapter
        except Exception:
            pass

        # Priority 1: Hardware-Accelerated Local Engine (Ollama with NVIDIA CUDA GPU)
        if await self._is_ollama_alive():
            try:
                payload = {
                    "model": req_model,
                    "messages": [{"role": m.role, "content": m.content} for m in request.messages],
                    "stream": False,
                    "options": {
                        "temperature": request.temperature,
                        "num_predict": request.max_tokens or 2048
                    }
                }
                async with httpx.AsyncClient(timeout=60.0) as http:
                    res = await http.post("http://localhost:11434/api/chat", json=payload)
                    if res.status_code == 200:
                        data = res.json()
                        content = data.get("message", {}).get("content", "")
                        display_name = f"{req_model} (GPU Accelerated)"
                        if active_adapter:
                            display_name += f" + Adapter: {os.path.basename(active_adapter)}"
                        return ChatResponse(
                            content=content,
                            model=display_name,
                            usage=None
                        )
            except Exception as e:
                self._last_local_error = f"Ollama error: {str(e)}"
                print(f"[Nullpk] Ollama daemon inference failed for model '{req_model}': {e}. Falling back to standalone GGUF...")

        # Priority 2: 100% Standalone Embedded GGUF (No Daemons, CPU/Embedded)
        clean_model = (request.model or "").strip()
        if clean_model.endswith(".gguf"):
            cand = os.path.join(self.models_dir, clean_model)
        else:
            cand = os.path.join(self.models_dir, f"{clean_model}.gguf")

        target_path = cand if os.path.exists(cand) else self.gguf_path

        if os.path.exists(target_path):
            try:
                if self.llama_engine is None or getattr(self, "_loaded_path", None) != target_path:
                    from llama_cpp import Llama
                    print(f"[Nullpk] Loading standalone model from {target_path}...")
                    try:
                        self.llama_engine = Llama(
                            model_path=target_path,
                            n_ctx=4096,
                            n_gpu_layers=-1, # Automatically offload to GPU if available
                            chat_format="chatml",
                            verbose=False
                        )
                    except Exception as gpu_err:
                        print(f"[Nullpk] GPU offload notice ({gpu_err}), running on optimized CPU...")
                        self.llama_engine = Llama(
                            model_path=target_path,
                            n_ctx=4096,
                            n_gpu_layers=0, # Pure CPU execution
                            chat_format="chatml",
                            verbose=False
                        )
                    self._loaded_path = target_path

                messages = [{"role": m.role, "content": m.content} for m in request.messages]
                output = self.llama_engine.create_chat_completion(
                    messages=messages,
                    temperature=request.temperature,
                    max_tokens=request.max_tokens or 2048
                )
                content = output["choices"][0]["message"]["content"]
                return ChatResponse(
                    content=content,
                    model=f"nullpk ({os.path.basename(target_path)} Standalone GGUF)",
                    usage=output.get("usage")
                )
            except Exception as e:
                self._last_local_error = f"Standalone GGUF error: {str(e)}"
                print(f"[Nullpk] Standalone GGUF execution failed: {e}")

        # Both local options failed — do NOT escalate to cloud teacher unless training mode is requested
        err_detail = getattr(self, "_last_local_error", "No local engine available.")
        return ChatResponse(
            content=(
                f"⚠️ **[Nullpk Local Engine Notice]**:\n\n"
                f"Neither the accelerated Ollama runtime nor the standalone GGUF model could be executed.\n\n"
                f"**Engine Details:** {err_detail}\n\n"
                f"**Quick Fix:**\n"
                f"• In your terminal, run: `ollama run nullpk` to start the background engine\n"
                f"• Or verify the standalone model file at `services/ai-core/models/nullpk-3b.gguf`"
            ),
            model="nullpk-local-notice",
            usage=None
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterable[str]:
        # Fast GPU streaming via Ollama if available
        if await self._is_ollama_alive():
            try:
                payload = {
                    "model": "nullpk",
                    "messages": [{"role": m.role, "content": m.content} for m in request.messages],
                    "stream": True,
                    "options": {
                        "temperature": request.temperature,
                        "num_predict": request.max_tokens or 2048
                    }
                }
                async with httpx.AsyncClient(timeout=60.0) as http:
                    async with http.stream("POST", "http://localhost:11434/api/chat", json=payload) as res:
                        async for line in res.aiter_lines():
                            if line:
                                try:
                                    data = json.loads(line)
                                    delta = data.get("message", {}).get("content", "")
                                    if delta:
                                        yield delta
                                except Exception:
                                    pass
                return
            except Exception as e:
                print(f"[Nullpk stream] Ollama stream fallback: {e}")

        # Fallback to standalone embedded GGUF engine
        clean_model = (request.model or "").strip()
        cand = os.path.join(self.models_dir, clean_model if clean_model.endswith(".gguf") else f"{clean_model}.gguf")
        target_path = cand if os.path.exists(cand) else self.gguf_path

        if os.path.exists(target_path):
            try:
                if self.llama_engine is None or getattr(self, "_loaded_path", None) != target_path:
                    from llama_cpp import Llama
                    self.llama_engine = Llama(
                        model_path=target_path,
                        n_ctx=4096,
                        n_gpu_layers=-1,
                        chat_format="chatml",
                        verbose=False
                    )
                    self._loaded_path = target_path

                messages = [{"role": m.role, "content": m.content} for m in request.messages]
                output = self.llama_engine.create_chat_completion(
                    messages=messages,
                    temperature=request.temperature,
                    max_tokens=request.max_tokens or 2048,
                    stream=True
                )
                for chunk in output:
                    delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                    if delta:
                        yield delta
                return
            except Exception as e:
                print(f"[Nullpk stream] Standalone GGUF fallback: {e}")

        resp = await self.chat(request)
        yield resp.content

    def supports_tools(self) -> bool:
        return True
