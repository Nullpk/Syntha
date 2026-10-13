# Real Fine-Tuning Pipeline (QLoRA / LoRA)

## 1. Principles
- **No Simulated Training:** Nexus never reports artificial training loss, fake accuracy curves, or simulated progress.
- **Hardware-Aware Feasibility:** The trainer validates available VRAM and system memory before allocating batch buffers.

## 2. Training Architecture
- **Frameworks:** PyTorch, HuggingFace `transformers`, `peft`, and `bitsandbytes` (4-bit quantization).
- **Configuration (`TrainingConfig`):**
  - Base model path (e.g. Qwen 2.5, Llama 3)
  - LoRA rank ($r=8$ or $r=16$) and alpha ($\alpha=16$ or $\alpha=32$)
  - Target modules (`q_proj`, `v_proj`, `k_proj`, `o_proj`)
  - Batch size and gradient accumulation
  - Learning rate, warmup steps, and cosine scheduler
  - Quantization mode (4-bit NF4 / 8-bit / FP16)
- **Background Worker:** Runs in an isolated process to keep the Tauri desktop UI responsive. Periodically yields actual loss metrics, epoch progression, and memory footprint.
- **Artifact Export:** Checkpoints are saved in `safetensors` format with PEFT configuration manifests.
