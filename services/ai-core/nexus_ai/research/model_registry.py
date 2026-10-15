import os
import json
import hashlib
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.research.model_registry")

class ModelLineage(BaseModel):
    model_id: str
    base_architecture: str
    base_model: str
    base_revision: str = "main"
    tokenizer: str
    parameter_count: str
    quantization: str = "Q4_K_M"
    training_dataset: Optional[str] = None
    training_method: str = "base"  # base, SFT, QLoRA, DPO, RLVR
    adapter_version: Optional[str] = None
    evaluation_results: Dict[str, float] = Field(default_factory=dict)
    deployment_artifact: Optional[str] = None
    artifact_hash: Optional[str] = None
    license: str = "Apache-2.0"
    created_at: str = Field(default_factory=lambda: "")
    metadata: Dict[str, Any] = Field(default_factory=dict)

class ModelRegistry:
    """
    Manages immutable model identities, lineage history, licensing, and
    artifact provenance for Nullpk and candidate models.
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
        """Initializes known model baselines with verified lineage."""
        if "nullpk-3b" not in self._models:
            self.register_model(ModelLineage(
                model_id="nullpk-3b",
                base_architecture="qwen2",
                base_model="Qwen/Qwen2.5-3B-Instruct",
                base_revision="v1.0",
                tokenizer="Qwen/Qwen2.5-3B-Instruct",
                parameter_count="3.09B",
                quantization="Q4_K_M",
                training_method="base_distillation",
                deployment_artifact="models/nullpk-3b.gguf",
                license="Apache-2.0",
                metadata={"context_window": 8192, "target_ram_mb": 2200}
            ))

        if "nullpk-1.5b" not in self._models:
            self.register_model(ModelLineage(
                model_id="nullpk-1.5b",
                base_architecture="qwen2",
                base_model="Qwen/Qwen2.5-1.5B-Instruct",
                base_revision="v1.0",
                tokenizer="Qwen/Qwen2.5-1.5B-Instruct",
                parameter_count="1.54B",
                quantization="Q4_K_M",
                training_method="base_distillation",
                deployment_artifact="models/nullpk-1.5b.gguf",
                license="Apache-2.0",
                metadata={"context_window": 8192, "target_ram_mb": 1400}
            ))

    def register_model(self, model: ModelLineage) -> ModelLineage:
        # Calculate artifact hash if artifact exists
        if model.deployment_artifact and os.path.exists(model.deployment_artifact):
            model.artifact_hash = self.compute_file_hash(model.deployment_artifact)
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
