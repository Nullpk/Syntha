import os
from typing import List, Optional, Dict
from pydantic import BaseModel, Field

# Mapping of inference GGUF artifacts to compatible Hugging Face training weights
GGUF_TO_HF_BASE_MODELS: Dict[str, str] = {
    "nullpk-1.5b.gguf": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
    "nullpk-1.5b": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
    "nullpk-3b.gguf": "Qwen/Qwen2.5-3B-Instruct",
    "nullpk-3b": "Qwen/Qwen2.5-3B-Instruct",
    "nullpk": "Qwen/Qwen2.5-Coder-1.5B-Instruct"
}

class TrainingConfig(BaseModel):
    base_model: str = "nullpk-3b"
    base_revision: Optional[str] = None
    validation_dataset_path: Optional[str] = None
    validation_dataset_sha256: Optional[str] = None
    snapshot_id: Optional[str] = None
    dataset_path: str
    allow_unreviewed_dataset: bool = False
    dataset_sha256: Optional[str] = None
    output_dir: Optional[str] = None
    lora_r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    target_modules: List[str] = Field(default_factory=lambda: ["q_proj", "v_proj", "k_proj", "o_proj"])
    learning_rate: float = 2e-4
    batch_size: int = 1
    gradient_accumulation_steps: int = 4
    num_epochs: int = 3
    max_seq_length: int = 1024
    warmup_steps: int = 5
    quantization_4bit: bool = True
    seed: int = 42

    def resolve_base_model_hf_path(self) -> str:
        """
        Translates desktop GGUF inference names to genuine Hugging Face base models.
        """
        clean_name = self.base_model.strip().lower()
        if clean_name in GGUF_TO_HF_BASE_MODELS:
            return GGUF_TO_HF_BASE_MODELS[clean_name]
        return self.base_model

    def get_output_dir(self) -> str:
        if self.output_dir:
            return self.output_dir
        base = os.path.dirname(os.path.abspath(__file__))
        return os.path.abspath(os.path.join(base, "..", "..", "adapters"))
