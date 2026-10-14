# Real Fine-Tuning Pipeline (QLoRA / LoRA)

## 1. Principles
- **No Simulated Training:** Nexus never reports artificial training loss, fake accuracy curves, or simulated progress. Every reported metric originates directly from PyTorch loss calculations.
- **Hardware-Aware Feasibility:** The `HardwarePlanner` inspects actual CUDA VRAM, system memory, and compute devices before allocating buffers, recommending micro-batch size and 4-bit NF4 quantization.
- **GGUF vs Training Weights Distinction:** GGUF files are runtime inference artifacts (used by llama.cpp/Ollama). Fine-tuning trains against compatible Hugging Face base checkpoints (e.g., `Qwen/Qwen2.5-Coder-1.5B-Instruct` or `Qwen/Qwen2.5-Coder-3B-Instruct`), producing legitimate PEFT adapters (`adapter_model.safetensors`).

## 2. Training Lifecycle States
A fine-tuning job advances through strict, auditable states:
1. `QUEUED`: Job received and persisted in SQLite.
2. `PREFLIGHT`: Environment dependency check (validating `torch`, `peft`, `transformers`) and hardware planning.
3. `PREPARING_DATASET`: Tokenizing JSONL dataset rows using model-specific chat templates.
4. `LOADING_MODEL`: Loading base model in 4-bit NF4 / FP16 and initializing PEFT LoRA target modules (`q_proj`, `v_proj`, `k_proj`, `o_proj`).
5. `TRAINING`: Running genuine forward passes, computing cross-entropy loss, backpropagating gradients, and applying optimizer steps.
6. `SAVING`: Writing PEFT adapter configuration and weights via `save_pretrained`.
7. `VERIFYING_ARTIFACT`: Executing `AdapterValidator` on produced safetensors file.
8. `COMPLETED` / `FAILED` / `CANCELLED` / `INTERRUPTED`: Durable terminal states.

## 3. Two-Layer Learning Architecture
- **Layer A (Immediate Skill Acquisition):** When a verified task succeeds (e.g. parametric box in CAD), `SkillCompiler` extracts a parameterized workflow with typed input schemas (e.g., `width`, `height`, `depth`). Nullpk can immediately execute this skill with new user dimensions via `SkillExecutor` without waiting for neural retraining.
- **Layer B (Neural Fine-Tuning):** Verified, consent-eligible trajectories are curated into leak-free dataset snapshots by `DatasetCurator`. When sufficient examples accumulate, `RealTrainingWorker` executes QLoRA fine-tuning to permanently improve Nullpk's foundational weights.
