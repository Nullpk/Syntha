import os
import json
import time
import logging
from typing import Dict, Any, Callable, Optional, Generator, Tuple
from nexus_ai.forge.training_config import TrainingConfig
from nexus_ai.forge.hardware_planner import hardware_planner
from nexus_ai.forge.adapter_validator import adapter_validator

logger = logging.getLogger("nexus.forge.worker")

class RealTrainingWorker:
    """
    Executes real fine-tuning using PyTorch, Transformers, and PEFT.
    No simulated losses or fake weights. Reports truthful failure if ML dependencies
    are not installed in the local environment.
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
        from transformers import AutoTokenizer, AutoModelForCausalLM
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
        tokenizer = AutoTokenizer.from_pretrained(hf_model_id, trust_remote_code=True)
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

        model_kwargs: Dict[str, Any] = {"trust_remote_code": True}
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
        logger.info(f"Trainable params: {trainable_params} / {all_param} ({100 * trainable_params / all_param:.2f}%)")

        # 4. Prepare and tokenize dataset
        if progress_callback:
            progress_callback({"status": "PREPARING_DATASET", "trainable_params": trainable_params, "all_params": all_param})

        with open(self.config.dataset_path, "r", encoding="utf-8") as f:
            dataset_rows = [json.loads(line) for line in f if line.strip()]

        if not dataset_rows:
            raise ValueError(f"Dataset at {self.config.dataset_path} contains no valid rows.")

        tokenized_examples = []
        for row in dataset_rows:
            prompt_text = f"### Instruction:\n{row.get('instruction', '')}\n\n### Response:\n{row.get('output', '')}"
            enc = tokenizer(prompt_text, truncation=True, max_length=self.config.max_seq_length, return_tensors="pt")
            input_ids = enc["input_ids"]
            labels = input_ids.clone()
            tokenized_examples.append({"input_ids": input_ids, "labels": labels})

        # 5. Execute genuine training loop
        peft_model.train()
        optimizer = torch.optim.AdamW(peft_model.parameters(), lr=self.config.learning_rate)

        total_steps = len(tokenized_examples) * self.config.num_epochs
        step_idx = 0
        latest_loss = 0.0

        adapter_dir = os.path.join(self.config.get_output_dir(), f"adapter_{int(time.time())}")
        os.makedirs(adapter_dir, exist_ok=True)

        for epoch in range(1, self.config.num_epochs + 1):
            for batch_data in tokenized_examples:
                if self.should_cancel:
                    logger.info("Training cancelled cooperatively by worker.")
                    return {"status": "CANCELLED", "adapter_dir": None}

                step_idx += 1
                b_inputs = batch_data["input_ids"].to(peft_model.device)
                b_labels = batch_data["labels"].to(peft_model.device)

                optimizer.zero_grad()
                outputs = peft_model(input_ids=b_inputs, labels=b_labels)
                loss = outputs.loss
                loss.backward()
                optimizer.step()

                latest_loss = float(loss.item())

                # Measure actual GPU VRAM if CUDA available
                vram_alloc = torch.cuda.memory_allocated() / (1024 ** 3) if hw["cuda_available"] else None
                vram_peak = torch.cuda.max_memory_allocated() / (1024 ** 3) if hw["cuda_available"] else None

                if progress_callback:
                    progress_callback({
                        "status": "TRAINING",
                        "epoch": epoch,
                        "step": step_idx,
                        "total_steps": total_steps,
                        "train_loss": round(latest_loss, 4),
                        "vram_allocated_gb": round(vram_alloc, 2) if vram_alloc is not None else None,
                        "vram_peak_gb": round(vram_peak, 2) if vram_peak is not None else None
                    })

        # 6. Save legitimate PEFT adapter weights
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

        return {
            "status": "COMPLETED",
            "adapter_dir": adapter_dir,
            "final_train_loss": round(latest_loss, 4),
            "total_steps": step_idx,
            "trainable_params": trainable_params,
            "metadata": val_meta
        }

Tuple_Check = Any
