import os
from typing import List, Optional
from pydantic import BaseModel, Field

class TrainingConfig(BaseModel):
    base_model: str = "nullpk-1.5b"
    dataset_path: str
    output_dir: Optional[str] = None
    lora_r: int = 8
    lora_alpha: int = 16
    lora_dropout: float = 0.05
    target_modules: List[str] = Field(default_factory=lambda: ["q_proj", "v_proj", "k_proj", "o_proj"])
    learning_rate: float = 2e-4
    batch_size: int = 1
    gradient_accumulation_steps: int = 4
    num_epochs: int = 3
    max_seq_length: int = 1024
    warmup_steps: int = 5
    seed: int = 42

    def get_output_dir(self) -> str:
        if self.output_dir:
            return self.output_dir
        base = os.path.dirname(os.path.abspath(__file__))
        return os.path.abspath(os.path.join(base, "..", "..", "adapters"))
