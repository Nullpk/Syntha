# Nexus AI — Local LLM Weights Directory

This folder holds the standalone quantized GGUF weights for Nullpk's native GPU/in-process engine.

> **Note:** `.gguf` files are excluded from git because of GitHub's 100MB file limit.

---

### How to Automatically Download on a Fresh Git Clone

Run the setup script from the root repository directory:

```bash
npm run setup:models
# or
python scripts/download_models.py
```

This will automatically check for existing local cache or stream download the models with progress indicators.

---

### Manual Download Links

If you prefer to download directly via browser or `curl`/`wget`:

| Model Name | Target Path | Direct Download Link | Size |
| :--- | :--- | :--- | :--- |
| **`nullpk-3b.gguf`** *(Recommended)* | `services/ai-core/models/nullpk-3b.gguf` | [Qwen2.5-3B-Instruct-Q4_K_M.gguf](https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf) | ~1.93 GB |
| **`nullpk-1.5b.gguf`** | `services/ai-core/models/nullpk-1.5b.gguf` | [qwen2.5-coder-1.5b-instruct-q4_k_m.gguf](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/main/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf) | ~986 MB |

---

### Custom Models

You can place **any `.gguf` model** inside this folder (e.g. `llama-3.2-3b.gguf`, `deepseek-coder-6.7b.gguf`).  
Nexus AI will automatically discover it on startup and make it available in the chat dropdown.
