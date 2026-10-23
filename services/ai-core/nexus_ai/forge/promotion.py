import os
import sys
import json
import time
import uuid
import hashlib
import logging
from typing import Dict, Any, List, Optional, Tuple
from pydantic import BaseModel, Field

from nexus_ai.forge.evaluator import EvaluationReport
from nexus_ai.forge.adapter_validator import adapter_validator

logger = logging.getLogger("nexus.forge.promotion")

class ActiveDeploymentManifest(BaseModel):
    deployment_id: str = Field(default_factory=lambda: f"deploy_{uuid.uuid4().hex[:10]}")
    model_id: str
    base_artifact: str
    base_artifact_hash: Optional[str] = None
    adapter_id: Optional[str] = None
    adapter_dir: Optional[str] = None
    adapter_gguf_path: Optional[str] = None
    adapter_hash: Optional[str] = None
    runtime: str = "llama_cpp_native_gpu"
    load_status: str = "BASE_ONLY"  # BASE_ONLY, ACTIVE, FAILED, ROLLED_BACK
    benchmark_report_id: Optional[str] = None
    promotion_time: float = Field(default_factory=time.time)
    previous_deployment_id: Optional[str] = None

class PromotionRecord(BaseModel):
    id: str = Field(default_factory=lambda: f"prom_{int(time.time())}")
    model_id: str
    adapter_path: str
    adapter_gguf_path: Optional[str] = None
    previous_adapter_path: Optional[str] = None
    previous_baseline_model: str
    accuracy_improvement_pct: float
    regression_detected: bool
    status: str  # "PROMOTED", "REJECTED: ...", "ROLLED_BACK"
    promoted_at: float = Field(default_factory=time.time)
    deployment_manifest: Optional[ActiveDeploymentManifest] = None

from enum import Enum

class SmokeTestStatus(str, Enum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    NOT_RUN = "NOT_RUN"
    INCONCLUSIVE = "INCONCLUSIVE"

class ModelPromoter:
    """
    Manages genuine model adapter promotion, atomic deployment manifests, and rollback.
    Enforces strict gates:
    - Physical artifact integrity.
    - Base model and tensor compatibility.
    - Deterministic smoke test execution in live runtime.
    - Held-out evaluation gates (no regression, verified improvement).
    """
    def __init__(self, state_file: Optional[str] = None):
        base = os.path.dirname(os.path.abspath(__file__))
        self.root_dir = os.path.abspath(os.path.join(base, "..", ".."))
        self.state_file = state_file or os.path.join(self.root_dir, "promotion_state.json")
        manifest_dir = os.path.dirname(os.path.abspath(self.state_file))
        self.manifest_file = os.path.join(manifest_dir, "active_deployment.json")
        self.history: List[PromotionRecord] = []
        self.active_deployment: Optional[ActiveDeploymentManifest] = None
        self._load_state()

    @property
    def active_adapter(self) -> Optional[str]:
        if self.active_deployment and self.active_deployment.load_status == "ACTIVE":
            return self.active_deployment.adapter_dir or self.active_deployment.adapter_gguf_path
        return None

    def get_active_deployment(self) -> Optional[ActiveDeploymentManifest]:
        return self.active_deployment

    def _hash_file(self, path: str) -> Optional[str]:
        if not path or not os.path.exists(path):
            return None
        # Fast path: check model_registry for already registered and verified models
        try:
            from nexus_ai.research.model_registry import model_registry
            base_name = os.path.basename(path)
            for m in model_registry.list_models():
                if m.deployment_artifact and os.path.basename(m.deployment_artifact) == base_name and m.artifact_hash:
                    return m.artifact_hash
        except Exception:
            pass
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest()

    def _load_state(self):
        # Load active deployment manifest
        if os.path.exists(self.manifest_file):
            try:
                with open(self.manifest_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    base_art = data.get("base_artifact")
                    if base_art and not os.path.isabs(base_art):
                        data["base_artifact"] = os.path.abspath(os.path.join(self.root_dir, base_art))
                    self.active_deployment = ActiveDeploymentManifest(**data)
            except Exception as e:
                logger.warning(f"Failed to load active deployment manifest: {e}")

        # Load promotion history
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.history = [PromotionRecord(**r) for r in data.get("history", [])]
            except Exception as e:
                logger.warning(f"Failed to load promotion state: {e}")

    def _save_state(self):
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump({
                    "active_adapter": self.active_adapter,
                    "active_deployment_id": self.active_deployment.deployment_id if self.active_deployment else None,
                    "history": [r.model_dump() for r in self.history]
                }, f, indent=2)

            if self.active_deployment:
                with open(self.manifest_file, "w", encoding="utf-8") as f:
                    json.dump(self.active_deployment.model_dump(), f, indent=2)
            elif os.path.exists(self.manifest_file):
                os.remove(self.manifest_file)
        except Exception as e:
            logger.error(f"Failed to save promotion state: {e}")

    def test_adapter_runtime_smoke(
        self,
        base_gguf_path: str,
        lora_gguf_path: str,
        require_models_present: bool = False
    ) -> Tuple[SmokeTestStatus, Optional[str]]:
        """
        Executes a deterministic runtime smoke test to verify that llama.cpp
        can actually load and execute inference with the specified LoRA adapter.
        """
        if not os.path.exists(base_gguf_path):
            msg = f"Base GGUF model not present at {base_gguf_path}"
            logger.info(f"{msg}; runtime smoke test marked NOT_RUN.")
            return (SmokeTestStatus.FAILED if require_models_present else SmokeTestStatus.NOT_RUN), msg
        if not os.path.exists(lora_gguf_path):
            msg = f"GGUF LoRA adapter not present at {lora_gguf_path}"
            logger.info(f"{msg}; runtime smoke test marked NOT_RUN.")
            return (SmokeTestStatus.FAILED if require_models_present else SmokeTestStatus.NOT_RUN), msg

        try:
            try:
                from llama_cpp import Llama, llama_supports_gpu_offload
            except ImportError:
                venv_site = os.path.abspath(os.path.join(self.root_dir, "venv", "Lib", "site-packages"))
                if os.path.exists(venv_site) and venv_site not in sys.path:
                    sys.path.insert(0, venv_site)
                    dll_dir = os.path.join(venv_site, "llama_cpp", "lib")
                    if os.path.exists(dll_dir) and sys.platform == "win32":
                        try:
                            os.add_dll_directory(dll_dir)
                        except Exception:
                            pass
                from llama_cpp import Llama, llama_supports_gpu_offload
            gpu_supported = llama_supports_gpu_offload()

            engine = Llama(
                model_path=base_gguf_path,
                lora_path=lora_gguf_path,
                lora_scale=1.0,
                n_ctx=512,
                n_gpu_layers=-1 if gpu_supported else 0,
                verbose=False
            )
            # Perform quick single token generation test
            test_prompt = "Hello"
            output = engine.create_chat_completion(
                messages=[{"role": "user", "content": test_prompt}],
                max_tokens=2,
                temperature=0.0
            )
            del engine
            if output and "choices" in output:
                return SmokeTestStatus.PASSED, None
            return SmokeTestStatus.INCONCLUSIVE, "Smoke test produced no choices output."
        except Exception as e:
            logger.error(f"Runtime smoke test failed with adapter {lora_gguf_path}: {e}")
            return SmokeTestStatus.FAILED, str(e)

    def promote_candidate(
        self,
        evaluation: EvaluationReport,
        adapter_path: str,
        min_improvement_pct: float = 0.0,
        require_smoke_test: bool = False
    ) -> PromotionRecord:
        improvement = evaluation.candidate_accuracy_pct - evaluation.baseline_accuracy_pct

        from nexus_ai.forge.evaluation_gate import promotion_evaluation_errors
        errors = promotion_evaluation_errors(evaluation,
            self._hash_file(os.path.join(adapter_path, 'adapter.gguf')), min_improvement_pct)
        if errors:
            record = PromotionRecord(model_id=evaluation.candidate_model, adapter_path=adapter_path,
                previous_adapter_path=self.active_adapter, previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement, regression_detected=evaluation.regression_detected,
                status='REJECTED: ' + ' '.join(errors))
            self.history.append(record)
            self._save_state()
            return record

        # 1. Gate Check: Adapter directory and physical files integrity
        val_ok, val_msg, val_meta = adapter_validator.validate_adapter_dir(adapter_path)
        if not val_ok:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                previous_adapter_path=self.active_adapter,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=evaluation.regression_detected,
                status=f"REJECTED: {val_msg}"
            )
            self.history.append(rec)
            self._save_state()
            return rec

        # 2. Gate Check: Ensure GGUF LoRA adapter exists or convert it
        gguf_adapter_path = os.path.join(adapter_path, "adapter.gguf")
        if not os.path.exists(gguf_adapter_path):
            from nexus_ai.forge.lora_converter import lora_converter
            c_ok, c_path, _ = lora_converter.convert_peft_to_gguf(adapter_path, gguf_adapter_path)
            if not c_ok:
                rec = PromotionRecord(
                    model_id=evaluation.candidate_model,
                    adapter_path=adapter_path,
                    previous_adapter_path=self.active_adapter,
                    previous_baseline_model=evaluation.baseline_model,
                    accuracy_improvement_pct=improvement,
                    regression_detected=evaluation.regression_detected,
                    status=f"REJECTED: GGUF LoRA conversion failed: {c_path}"
                )
                self.history.append(rec)
                self._save_state()
                return rec

        # 3. Gate Check: Base model resolution and runtime smoke test
        from nexus_ai.forge.training_config import GGUF_TO_HF_BASE_MODELS
        models_dir = os.path.join(self.root_dir, "models")
        # Determine candidate base GGUF
        base_hint = evaluation.baseline_model.lower()
        adapter_cfg_file = os.path.join(adapter_path, "adapter_config.json")
        if os.path.exists(adapter_cfg_file):
            try:
                with open(adapter_cfg_file, "r") as f:
                    cfg_json = json.load(f)
                    base_hint += " " + str(cfg_json.get("base_model_name_or_path", "")).lower()
            except Exception:
                pass

        cand_base_name = "nullpk-1.5b.gguf" if "1.5b" in base_hint else "nullpk-3b.gguf"
        base_gguf = os.path.join(models_dir, cand_base_name)
        if self._hash_file(base_gguf) != evaluation.base_artifact_sha256:
            record = PromotionRecord(model_id=evaluation.candidate_model,adapter_path=adapter_path,
                previous_adapter_path=self.active_adapter,previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,regression_detected=evaluation.regression_detected,
                status='REJECTED: Base model bytes do not match the outcome evaluation.')
            self.history.append(record)
            self._save_state()
            return record

        smoke_status, smoke_err = self.test_adapter_runtime_smoke(
            base_gguf, gguf_adapter_path, require_models_present=require_smoke_test
        )
        if smoke_status == SmokeTestStatus.FAILED:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                adapter_gguf_path=gguf_adapter_path,
                previous_adapter_path=self.active_adapter,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=evaluation.regression_detected,
                status=f"REJECTED: Runtime smoke test failed: {smoke_err}"
            )
            self.history.append(rec)
            self._save_state()
            return rec
        if smoke_status != SmokeTestStatus.PASSED:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                adapter_gguf_path=gguf_adapter_path,
                previous_adapter_path=self.active_adapter,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=evaluation.regression_detected,
                status=f"REJECTED: Runtime smoke test {smoke_status.value} ({smoke_err})"
            )
            self.history.append(rec)
            self._save_state()
            return rec

        # 4. Gate Check: Regression check
        if evaluation.regression_detected:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                adapter_gguf_path=gguf_adapter_path,
                previous_adapter_path=self.active_adapter,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=True,
                status="REJECTED: Performance regression detected relative to baseline."
            )
            self.history.append(rec)
            self._save_state()
            return rec

        # 5. Gate Check: Minimum accuracy improvement threshold
        if improvement < min_improvement_pct:
            rec = PromotionRecord(
                model_id=evaluation.candidate_model,
                adapter_path=adapter_path,
                adapter_gguf_path=gguf_adapter_path,
                previous_adapter_path=self.active_adapter,
                previous_baseline_model=evaluation.baseline_model,
                accuracy_improvement_pct=improvement,
                regression_detected=False,
                status=f"REJECTED: Improvement {improvement}% below required {min_improvement_pct}%."
            )
            self.history.append(rec)
            self._save_state()
            return rec

        # 6. Atomic Promotion Manifest Creation
        prev_dep_id = self.active_deployment.deployment_id if self.active_deployment else None
        prev_adapter = self.active_adapter

        deployment = ActiveDeploymentManifest(
            model_id=evaluation.candidate_model,
            base_artifact=base_gguf,
            base_artifact_hash=self._hash_file(base_gguf),
            adapter_id=os.path.basename(adapter_path),
            adapter_dir=adapter_path,
            adapter_gguf_path=gguf_adapter_path,
            adapter_hash=self._hash_file(gguf_adapter_path),
            runtime="llama_cpp_native_gpu",
            load_status="ACTIVE",
            benchmark_report_id=evaluation.report_id,
            promotion_time=time.time(),
            previous_deployment_id=prev_dep_id
        )

        self.active_deployment = deployment

        rec = PromotionRecord(
            model_id=evaluation.candidate_model,
            adapter_path=adapter_path,
            adapter_gguf_path=gguf_adapter_path,
            previous_adapter_path=prev_adapter,
            previous_baseline_model=evaluation.baseline_model,
            accuracy_improvement_pct=improvement,
            regression_detected=False,
            status="PROMOTED",
            deployment_manifest=deployment
        )
        self.history.append(rec)
        self._save_state()

        # Signal NullpkProvider to reload active engine
        try:
            from nexus_ai.providers.nullpk_provider import nullpk_provider_instance
            if nullpk_provider_instance:
                nullpk_provider_instance.reload_engine()
        except Exception:
            pass

        logger.info(f"Successfully promoted candidate {evaluation.candidate_model} with verified adapter {gguf_adapter_path}")
        return rec

    def rollback(self) -> Optional[PromotionRecord]:
        if not self.active_deployment:
            return None

        prev_id = self.active_deployment.previous_deployment_id
        prev_record = None
        for r in reversed(self.history):
            if r.status == "PROMOTED" and r.deployment_manifest and r.deployment_manifest.deployment_id == prev_id:
                prev_record = r
                break

        if prev_record and prev_record.deployment_manifest:
            self.active_deployment = prev_record.deployment_manifest
            self.active_deployment.load_status = "ACTIVE"
        else:
            # Fall back to base model only
            cand_base = self.active_deployment.base_artifact if self.active_deployment else "models/nullpk-3b.gguf"
            self.active_deployment = ActiveDeploymentManifest(
                model_id="nullpk-base",
                base_artifact=cand_base,
                base_artifact_hash=self._hash_file(cand_base),
                load_status="BASE_ONLY",
                promotion_time=time.time(),
                previous_deployment_id=self.active_deployment.deployment_id if self.active_deployment else None
            )

        rollback_record = PromotionRecord(
            model_id=self.active_deployment.model_id,
            adapter_path=self.active_deployment.adapter_dir or "",
            adapter_gguf_path=self.active_deployment.adapter_gguf_path,
            previous_adapter_path=self.active_adapter,
            previous_baseline_model=self.active_deployment.model_id,
            accuracy_improvement_pct=0.0,
            regression_detected=False,
            status="ROLLED_BACK",
            deployment_manifest=self.active_deployment
        )
        self.history.append(rollback_record)
        self._save_state()

        # Signal NullpkProvider to reload active engine
        try:
            from nexus_ai.providers.nullpk_provider import nullpk_provider_instance
            if nullpk_provider_instance:
                nullpk_provider_instance.reload_engine()
        except Exception:
            pass

        logger.info("Rolled back model deployment to base/previous manifest.")
        return rollback_record

model_promoter = ModelPromoter()
