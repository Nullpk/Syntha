import os
import json
import time
import logging
from typing import Dict, Any, Callable, Optional, Generator, Tuple, List
from nexus_ai.forge.training_config import TrainingConfig
from nexus_ai.forge.hardware_planner import hardware_planner
from nexus_ai.forge.adapter_validator import adapter_validator

logger = logging.getLogger("nexus.forge.worker")

class RealTrainingWorker:
    """
    Executes real fine-tuning using PyTorch, Transformers, and PEFT.
    - True gradient accumulation (gradient_accumulation_steps).
    - Response-only supervised loss (target masking with -100).
    - Chat template support for instruction formatting.
    - Real held-out evaluation loss (never synthetic).
    - Configurable learning rate warmup and scheduler.
    - Genuine PEFT adapter weight verification.
    """
    def __init__(self, config: TrainingConfig):
        self.config = config
        self.should_cancel = False

    def check_prerequisites(self) -> Tuple[bool, str]:
        try:
            import torch
            import transformers
            import peft
            return True, "All required ML training libraries (torch, transformers, peft) are available."
        except ImportError as e:
            return False, f"Missing fine-tuning dependency: {e.name}. Install torch, transformers, peft, accelerate to train locally."

    def _prepare_tokenized_example(self, tokenizer: Any, row: Dict[str, Any]) -> Dict[str, Any]:
        """
        Formats examples using chat template if available, and masks instruction tokens
        with -100 so loss is computed strictly on response tokens.
        """
        import torch

        messages = row.get("messages")
        if messages and isinstance(messages, list):
            # Extract prompt messages and assistant output
            final_assistant = max((i for i,m in enumerate(messages) if m.get('role') == 'assistant'), default=-1)
            if final_assistant < 0:
                raise ValueError('A training example needs an assistant response.')
            messages = messages[:final_assistant+1]
            prompt_msgs = messages[:-1]
            assistant_msgs = [messages[-1]]
            instruction = "\n".join(m.get("content", "") for m in prompt_msgs)
            output = assistant_msgs[-1].get("content", "") if assistant_msgs else ""
            if hasattr(tokenizer, "apply_chat_template") and getattr(tokenizer, "chat_template", None):
                try:
                    prompt_text = tokenizer.apply_chat_template(prompt_msgs, tokenize=False, add_generation_prompt=True)
                    full_text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
                except Exception:
                    prompt_text = f"### Instruction:\n{instruction}\n\n### Response:\n"
                    full_text = prompt_text + f"{output}{tokenizer.eos_token or ''}"
            else:
                prompt_text = f"### Instruction:\n{instruction}\n\n### Response:\n"
                full_text = prompt_text + f"{output}{tokenizer.eos_token or ''}"
        else:
            instruction = row.get("instruction", "")
            output = row.get("output", "")

            # Format using model chat template if present
            if hasattr(tokenizer, "apply_chat_template") and getattr(tokenizer, "chat_template", None):
                try:
                    messages_prompt = [{"role": "user", "content": instruction}]
                    prompt_text = tokenizer.apply_chat_template(messages_prompt, tokenize=False, add_generation_prompt=True)
                    messages_full = [
                        {"role": "user", "content": instruction},
                        {"role": "assistant", "content": output}
                    ]
                    full_text = tokenizer.apply_chat_template(messages_full, tokenize=False, add_generation_prompt=False)
                except Exception:
                    prompt_text = f"### Instruction:\n{instruction}\n\n### Response:\n"
                    full_text = prompt_text + f"{output}{tokenizer.eos_token or ''}"
            else:
                prompt_text = f"### Instruction:\n{instruction}\n\n### Response:\n"
                full_text = prompt_text + f"{output}{tokenizer.eos_token or ''}"

        prompt_enc = tokenizer(prompt_text, truncation=True, max_length=self.config.max_seq_length)
        prompt_len = len(prompt_enc["input_ids"])

        full_enc = tokenizer(full_text, truncation=True, max_length=self.config.max_seq_length, return_tensors="pt")
        input_ids = full_enc["input_ids"]
        labels = input_ids.clone()

        # Response-only loss: mask instruction tokens with -100
        mask_len = min(prompt_len, input_ids.shape[1])
        labels[0, :mask_len] = -100

        # Never turn a truncated instruction token into an invented response target.
        if (labels == -100).all():
            raise ValueError('Training example response was fully truncated; increase sequence length or shorten the example.')

        return {"input_ids": input_ids, "labels": labels}

    def run_training_loop(
        self,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None
    ) -> Dict[str, Any]:
        """
        Executes genuine gradient-descent optimization.
        """
        ok, msg = self.check_prerequisites()
        if not ok:
            raise RuntimeError(msg)

        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM, get_cosine_schedule_with_warmup, set_seed
        set_seed(self.config.seed)
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

        # 1. Resolve model identity
        hf_model_id = self.config.resolve_base_model_hf_path()
        logger.info(f"Starting QLoRA training on base model: {hf_model_id}")

        if progress_callback:
            progress_callback({"status": "LOADING_MODEL", "message": f"Loading base model {hf_model_id}..."})

        # 2. Determine hardware device & quantization
        hw = hardware_planner.inspect_hardware()
        device = "cuda:0" if hw["cuda_available"] else "cpu"

        # Load Tokenizer
        tokenizer = AutoTokenizer.from_pretrained(hf_model_id, trust_remote_code=False, revision=self.config.base_revision)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token

        # Load Base Model
        quant_config = None
        if hw["cuda_available"] and self.config.quantization_4bit:
            try:
                from transformers import BitsAndBytesConfig
                quant_config = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_quant_type="nf4",
                    bnb_4bit_use_double_quant=True,
                    bnb_4bit_compute_dtype=torch.float16
                )
            except ImportError:
                quant_config = None

        model_kwargs: Dict[str, Any] = {"trust_remote_code": False, "revision": self.config.base_revision}
        if quant_config and hw["cuda_available"]:
            model_kwargs["quantization_config"] = quant_config
            model_kwargs["device_map"] = "auto"
        elif hw["cuda_available"]:
            model_kwargs["torch_dtype"] = torch.float16
            model_kwargs["device_map"] = "auto"
        else:
            model_kwargs["torch_dtype"] = torch.float32

        base_model = AutoModelForCausalLM.from_pretrained(hf_model_id, **model_kwargs)

        if quant_config:
            base_model = prepare_model_for_kbit_training(base_model)

        # 3. Configure LoRA adapter
        lora_config = LoraConfig(
            r=self.config.lora_r,
            lora_alpha=self.config.lora_alpha,
            target_modules=self.config.target_modules,
            lora_dropout=self.config.lora_dropout,
            bias="none",
            task_type="CAUSAL_LM"
        )
        peft_model = get_peft_model(base_model, lora_config)
        trainable_params, all_param = peft_model.get_nb_trainable_parameters()
        def trainable_fingerprint():
            import hashlib
            fingerprint = hashlib.sha256()
            for name, parameter in sorted(peft_model.named_parameters()):
                if parameter.requires_grad:
                    fingerprint.update(name.encode('utf-8'))
                    fingerprint.update(parameter.detach().float().cpu().numpy().tobytes())
            return fingerprint.hexdigest()
        initial_trainable_hash = trainable_fingerprint()
        logger.info(f"Trainable params: {trainable_params} / {all_param} ({100 * trainable_params / all_param:.2f}%)")

        # 4. Prepare and tokenize dataset with held-out validation split
        if progress_callback:
            progress_callback({"status": "PREPARING_DATASET", "trainable_params": trainable_params, "all_params": all_param})

        import hashlib
        from nexus_ai.forge.trainer import FineTuningTrainer
        FineTuningTrainer.validate_dataset(self.config)
        with open(self.config.dataset_path, 'rb') as f:
            dataset_bytes = f.read()
        if not self.config.dataset_sha256 or hashlib.sha256(dataset_bytes).hexdigest() != self.config.dataset_sha256:
            raise ValueError('Training dataset changed after preflight validation.')
        dataset_rows = [json.loads(line) for line in dataset_bytes.decode('utf-8').splitlines() if line.strip()]

        if not dataset_rows:
            raise ValueError(f"Dataset at {self.config.dataset_path} contains no valid rows.")

        # A manual held-out file is pinned independently and never mixed into training.
        if self.config.validation_dataset_path:
            with open(self.config.validation_dataset_path, 'rb') as source:
                validation_bytes = source.read()
            if hashlib.sha256(validation_bytes).hexdigest() != self.config.validation_dataset_sha256:
                raise ValueError('Validation dataset changed after preflight.')
            train_rows = dataset_rows
            val_rows = [json.loads(line) for line in validation_bytes.decode('utf-8').splitlines() if line.strip()]
        elif len(dataset_rows) >= 5:
            val_size = max(1, int(len(dataset_rows) * 0.15))
            train_rows = dataset_rows[:-val_size]
            val_rows = dataset_rows[-val_size:]
        else:
            train_rows = dataset_rows
            val_rows = []

        train_examples = [self._prepare_tokenized_example(tokenizer, r) for r in train_rows]
        val_examples = [self._prepare_tokenized_example(tokenizer, r) for r in val_rows]

        # 5. Execute genuine training loop with functional gradient accumulation
        accum_steps = max(1, self.config.gradient_accumulation_steps)
        total_steps = len(train_examples) * self.config.num_epochs
        total_optimizer_steps = max(1, (total_steps + accum_steps - 1) // accum_steps)

        optimizer = torch.optim.AdamW(peft_model.parameters(), lr=self.config.learning_rate)
        scheduler = get_cosine_schedule_with_warmup(
            optimizer,
            num_warmup_steps=min(self.config.warmup_steps, max(1, total_optimizer_steps // 5)),
            num_training_steps=total_optimizer_steps
        )

        step_idx = 0
        optimizer_step_count = 0
        latest_loss = 0.0
        val_loss: Optional[float] = None

        adapter_dir = os.path.join(self.config.get_output_dir(), f"adapter_{int(time.time())}")
        os.makedirs(adapter_dir, exist_ok=True)

        import random
        random.seed(self.config.seed)
        torch.manual_seed(self.config.seed)
        peft_model.config.use_cache = False
        peft_model.gradient_checkpointing_enable()
        optimizer.zero_grad()
        peft_model.train()

        for epoch in range(1, self.config.num_epochs + 1):
            epoch_examples = list(train_examples)
            random.Random(self.config.seed + epoch).shuffle(epoch_examples)
            for i, batch_data in enumerate(epoch_examples):
                if self.should_cancel:
                    logger.info("Training cancelled cooperatively by worker.")
                    return {"status": "CANCELLED", "adapter_dir": None}

                step_idx += 1
                b_inputs = batch_data["input_ids"].to(peft_model.device)
                b_labels = batch_data["labels"].to(peft_model.device)

                outputs = peft_model(input_ids=b_inputs, labels=b_labels)
                if not torch.isfinite(outputs.loss):
                    raise RuntimeError('Non-finite training loss; refusing to save a candidate.')
                # Scale by the actual accumulation window, including a short final window.
                window_start = ((step_idx - 1) // accum_steps) * accum_steps
                window_size = min(accum_steps, total_steps - window_start)
                loss = outputs.loss / window_size
                loss.backward()

                latest_loss = float(outputs.loss.item())

                # Step optimizer when accumulation boundary reached or on final batch
                if (step_idx % accum_steps == 0) or (step_idx == total_steps):
                    optimizer.step()
                    scheduler.step()
                    optimizer.zero_grad()
                    optimizer_step_count += 1

                # Measure actual GPU VRAM if CUDA available
                vram_alloc = torch.cuda.memory_allocated() / (1024 ** 3) if hw["cuda_available"] else None
                vram_peak = torch.cuda.max_memory_allocated() / (1024 ** 3) if hw["cuda_available"] else None

                if progress_callback:
                    progress_callback({
                        "status": "TRAINING",
                        "epoch": epoch,
                        "step": step_idx,
                        "total_steps": total_steps,
                        "optimizer_steps": optimizer_step_count,
                        "train_loss": round(latest_loss, 4),
                        "val_loss": round(val_loss, 4) if val_loss is not None else None,
                        "learning_rate": scheduler.get_last_lr()[0],
                        "vram_allocated_gb": round(vram_alloc, 2) if vram_alloc is not None else None,
                        "vram_peak_gb": round(vram_peak, 2) if vram_peak is not None else None
                    })

            # End of epoch: evaluate real held-out validation loss if validation examples exist
            if val_examples:
                peft_model.eval()
                val_losses: List[float] = []
                with torch.no_grad():
                    for v_batch in val_examples:
                        v_in = v_batch["input_ids"].to(peft_model.device)
                        v_lbl = v_batch["labels"].to(peft_model.device)
                        v_out = peft_model(input_ids=v_in, labels=v_lbl)
                        val_losses.append(float(v_out.loss.item()))
                if val_losses:
                    val_loss = sum(val_losses) / len(val_losses)
                    logger.info(f"Epoch {epoch} held-out validation loss: {val_loss:.4f}")
                peft_model.train()

        # 6. Save legitimate PEFT adapter weights and tokenizer
        if progress_callback:
            progress_callback({"status": "SAVING", "message": "Saving trained adapter weights..."})

        peft_model.save_pretrained(adapter_dir)
        tokenizer.save_pretrained(adapter_dir)

        # 7. Validate produced adapter
        if progress_callback:
            progress_callback({"status": "VERIFYING_ARTIFACT", "message": "Verifying adapter integrity..."})

        val_ok, val_msg, val_meta = adapter_validator.validate_adapter_dir(adapter_dir)
        if not val_ok:
            raise RuntimeError(f"Trained adapter failed verification check: {val_msg}")

        # 8. Convert to llama.cpp GGUF LoRA artifact for deployment
        from nexus_ai.forge.lora_converter import lora_converter
        gguf_adapter_path = os.path.join(adapter_dir, "adapter.gguf")
        conv_ok, conv_path, conv_meta = lora_converter.convert_peft_to_gguf(
            adapter_dir=adapter_dir,
            output_gguf_path=gguf_adapter_path,
            architecture="qwen2"
        )
        if not conv_ok:
            logger.warning(f"GGUF LoRA conversion notice: {conv_path}")

        # Calculate artifact hashes
        import hashlib
        def _hash_file(p):
            if not os.path.exists(p):
                return None
            h = hashlib.sha256()
            with open(p, "rb") as fh:
                while c := fh.read(65536):
                    h.update(c)
            return h.hexdigest()

        val_meta['initial_trainable_sha256'] = initial_trainable_hash
        val_meta['final_trainable_sha256'] = trainable_fingerprint()
        val_meta['trainable_weights_changed'] = val_meta['initial_trainable_sha256'] != val_meta['final_trainable_sha256']

        val_meta["peft_weights_hash"] = _hash_file(os.path.join(adapter_dir, "adapter_model.safetensors"))
        val_meta["gguf_adapter_path"] = gguf_adapter_path if conv_ok else None
        val_meta["gguf_adapter_hash"] = _hash_file(gguf_adapter_path) if conv_ok else None

        # Clean GPU memory cache
        if hw["cuda_available"]:
            try:
                torch.cuda.empty_cache()
            except Exception:
                pass

        return {
            "status": "COMPLETED",
            "adapter_dir": adapter_dir,
            "adapter_gguf_path": gguf_adapter_path if conv_ok else None,
            "final_train_loss": round(latest_loss, 4),
            "final_val_loss": round(val_loss, 4) if val_loss is not None else None,
            "total_steps": step_idx,
            "optimizer_steps": optimizer_step_count,
            "trainable_params": trainable_params,
            "metadata": val_meta
        }
