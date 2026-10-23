import os
import json
import hashlib
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.research.model_registry")

class ModelLineage(BaseModel):
    model_id: str
    display_name: str = ""
    architecture: str = "qwen2"
    base_architecture: str = "qwen2"
    foundation_checkpoint: str = ""
    foundation_revision: str = "main"
    base_model: str = ""
    base_revision: str = "v1.0"
    tokenizer_id: str = ""
    tokenizer_revision: str = "main"
    tokenizer: str = ""
    parameter_count: str = ""
    training_precision: str = "fp16"
    quantization: str = "Q4_K_M"
    training_dataset: Optional[str] = None
    training_method: str = "base"  # base, SFT, QLoRA, DPO, RLVR
    training_base_checkpoint: Optional[str] = None
    adapter_version: Optional[str] = None
    active_adapter_id: Optional[str] = None
    active_adapter_hash: Optional[str] = None
    deployment_artifact_id: Optional[str] = None
    deployment_artifact: Optional[str] = None
    artifact_hash: Optional[str] = None
    evaluation_results: Dict[str, Any] = Field(default_factory=dict)
    license: str = "Apache-2.0"
    created_at: str = Field(default_factory=lambda: "")
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        if not self.display_name:
            self.display_name = self.model_id
        if not self.foundation_checkpoint and self.base_model:
            self.foundation_checkpoint = self.base_model
        if not self.base_model and self.foundation_checkpoint:
            self.base_model = self.foundation_checkpoint
        if not self.tokenizer_id and self.tokenizer:
            self.tokenizer_id = self.tokenizer
        if not self.tokenizer and self.tokenizer_id:
            self.tokenizer = self.tokenizer_id
        if not self.training_base_checkpoint and self.foundation_checkpoint:
            self.training_base_checkpoint = self.foundation_checkpoint

class ModelRegistry:
    """
    Manages immutable model identities, canonical lineage, licensing, and
    artifact provenance for Nullpk models and fine-tuned deployments.
    """
    def __init__(self, storage_dir: Optional[str] = None):
        if storage_dir is None:
            storage_dir = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "models")
            )
        self.storage_dir = storage_dir
        os.makedirs(self.storage_dir, exist_ok=True)
        self.manifest_path = os.path.join(self.storage_dir, "model_registry.json")
        self._models: Dict[str, ModelLineage] = {}
        self._load_registry()
        self._seed_default_models()

    def _load_registry(self):
        if os.path.exists(self.manifest_path):
            try:
                with open(self.manifest_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for item in data.get("models", []):
                        m = ModelLineage(**item)
                        self._models[m.model_id] = m
            except Exception as e:
                logger.error(f"Failed to load model registry: {e}")

    def _save_registry(self):
        try:
            with open(self.manifest_path, "w", encoding="utf-8") as f:
                json.dump(
                    {"models": [m.model_dump() for m in self._models.values()]},
                    f,
                    indent=2
                )
        except Exception as e:
            logger.error(f"Failed to persist model registry: {e}")

    def _seed_default_models(self):
        """Initializes canonical model baselines with verified lineage and artifact hashes."""
        # Canonical 3B Model: Qwen2.5-3B-Instruct
        p3b = os.path.join(self.storage_dir, "nullpk-3b.gguf")
        existing_3b = self._models.get("nullpk-3b")
        h3b = existing_3b.artifact_hash if existing_3b and existing_3b.artifact_hash else (self.compute_file_hash(p3b) if os.path.exists(p3b) else None)

        self.register_model(ModelLineage(
            model_id="nullpk-3b",
            display_name="Nullpk 3B (Native GPU Engine)",
            architecture="qwen2",
            base_architecture="qwen2",
            foundation_checkpoint="Qwen/Qwen2.5-3B-Instruct",
            foundation_revision="v1.0",
            base_model="Qwen/Qwen2.5-3B-Instruct",
            base_revision="v1.0",
            tokenizer_id="Qwen/Qwen2.5-3B-Instruct",
            tokenizer="Qwen/Qwen2.5-3B-Instruct",
            parameter_count="3.09B",
            training_precision="fp16",
            quantization="Q4_K_M",
            training_method="base_distillation",
            training_base_checkpoint="Qwen/Qwen2.5-3B-Instruct",
            deployment_artifact="models/nullpk-3b.gguf",
            deployment_artifact_id="artifact_nullpk_3b_gguf",
            artifact_hash=h3b,
            license="Apache-2.0",
            metadata={"context_window": 8192, "target_ram_mb": 2200}
        ))

        # Canonical 1.5B Model: Qwen2.5-Coder-1.5B-Instruct
        p15b = os.path.join(self.storage_dir, "nullpk-1.5b.gguf")
        existing_15b = self._models.get("nullpk-1.5b")
        h15b = existing_15b.artifact_hash if existing_15b and existing_15b.artifact_hash else (self.compute_file_hash(p15b) if os.path.exists(p15b) else None)

        self.register_model(ModelLineage(
            model_id="nullpk-1.5b",
            display_name="Nullpk 1.5B (Native GPU Foundation)",
            architecture="qwen2",
            base_architecture="qwen2",
            foundation_checkpoint="Qwen/Qwen2.5-Coder-1.5B-Instruct",
            foundation_revision="v1.0",
            base_model="Qwen/Qwen2.5-Coder-1.5B-Instruct",
            base_revision="v1.0",
            tokenizer_id="Qwen/Qwen2.5-Coder-1.5B-Instruct",
            tokenizer="Qwen/Qwen2.5-Coder-1.5B-Instruct",
            parameter_count="1.54B",
            training_precision="fp16",
            quantization="Q4_K_M",
            training_method="base_distillation",
            training_base_checkpoint="Qwen/Qwen2.5-Coder-1.5B-Instruct",
            deployment_artifact="models/nullpk-1.5b.gguf",
            deployment_artifact_id="artifact_nullpk_15b_gguf",
            artifact_hash=h15b,
            license="Apache-2.0",
            metadata={"context_window": 8192, "target_ram_mb": 1400}
        ))

    def register_model(self, model: ModelLineage) -> ModelLineage:
        if model.deployment_artifact:
            target_path = model.deployment_artifact
            if not os.path.isabs(target_path):
                # Check relative to storage_dir parent or storage_dir
                cand1 = os.path.join(self.storage_dir, "..", target_path)
                cand2 = os.path.join(self.storage_dir, os.path.basename(target_path))
                if os.path.exists(cand1):
                    target_path = cand1
                elif os.path.exists(cand2):
                    target_path = cand2
            if os.path.exists(target_path) and not model.artifact_hash:
                model.artifact_hash = self.compute_file_hash(target_path)
        self._models[model.model_id] = model
        self._save_registry()
        return model

    def get_model(self, model_id: str) -> Optional[ModelLineage]:
        return self._models.get(model_id)

    def list_models(self) -> List[ModelLineage]:
        return list(self._models.values())

    @staticmethod
    def compute_file_hash(filepath: str) -> str:
        sha256 = hashlib.sha256()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

model_registry = ModelRegistry()
