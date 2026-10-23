import os
import json
import tempfile
import pytest
import torch
import torch.nn as nn
from safetensors.torch import save_file

from nexus_ai.research.model_registry import model_registry
from nexus_ai.forge.lora_converter import lora_converter
from nexus_ai.forge.promotion import ModelPromoter, ActiveDeploymentManifest
from nexus_ai.forge.adapter_validator import adapter_validator
from nexus_ai.forge.evaluator import EvaluationReport
from nexus_ai.providers.nullpk_provider import NullpkProvider, ChatRequest


@pytest.fixture
def temp_workspace():
    with tempfile.TemporaryDirectory(prefix="nexus_e2e_") as tmp:
        yield tmp


def test_step_1_and_4_canonical_lineage():
    """Verify Canonical model lineage and identity."""
    models = model_registry.list_models()
    assert len(models) >= 2
    
    m15 = model_registry.get_model("nullpk-1.5b")
    assert m15 is not None
    assert m15.architecture == "qwen2"
    assert m15.foundation_checkpoint == "Qwen/Qwen2.5-Coder-1.5B-Instruct"
    assert m15.artifact_hash != ""
    assert m15.deployment_artifact.endswith("nullpk-1.5b.gguf")

    m3 = model_registry.get_model("nullpk-3b")
    assert m3 is not None
    assert m3.architecture == "qwen2"
    assert m3.foundation_checkpoint == "Qwen/Qwen2.5-3B-Instruct"
    assert m3.artifact_hash != ""


def test_step_3_and_4_genuine_optimizer_weight_updates(temp_workspace):
    """
    Step 4: Verify genuine gradient updates and non-zero parameter delta.
    Ensures optimizer steps genuinely alter adapter tensors and reduces loss.
    """
    torch.manual_seed(42)
    in_features = 64
    out_features = 64
    rank = 4

    class ToyLoRALayer(nn.Module):
        def __init__(self):
            super().__init__()
            self.weight = nn.Parameter(torch.randn(out_features, in_features), requires_grad=False)
            self.lora_A = nn.Parameter(torch.randn(rank, in_features), requires_grad=True)
            self.lora_B = nn.Parameter(torch.randn(out_features, rank) * 0.05, requires_grad=True)
            self.scaling = 2.0

        def forward(self, x):
            base_out = torch.matmul(x, self.weight.t())
            lora_out = torch.matmul(torch.matmul(x, self.lora_A.t()), self.lora_B.t()) * self.scaling
            return base_out + lora_out

    layer = ToyLoRALayer()
    initial_A = layer.lora_A.detach().clone()
    initial_B = layer.lora_B.detach().clone()

    optimizer = torch.optim.AdamW([layer.lora_A, layer.lora_B], lr=1e-2)
    criterion = nn.MSELoss()

    inputs = torch.randn(8, in_features)
    targets = torch.randn(8, out_features)

    # Perform real forward pass and backprop
    losses = []
    for step in range(5):
        optimizer.zero_grad()
        preds = layer(inputs)
        loss = criterion(preds, targets)
        loss.backward()

        assert layer.lora_A.grad is not None
        assert layer.lora_B.grad is not None
        assert layer.lora_A.grad.norm().item() > 0
        assert layer.lora_B.grad.norm().item() > 0
        
        optimizer.step()
        losses.append(loss.item())

    # Verify real updates occurred
    assert losses[-1] < losses[0], "Loss must decrease after optimizer steps"
    assert not torch.equal(initial_A, layer.lora_A), "LoRA A must update after genuine training"
    assert not torch.equal(initial_B, layer.lora_B), "LoRA B must update after genuine training"


def test_step_5_and_6_adapter_save_and_gguf_conversion(temp_workspace):
    """
    Step 5 & 7: Save PEFT adapter and convert to GGUF format compatible with llama.cpp.
    """
    adapter_dir = os.path.join(temp_workspace, "trained_peft_adapter")
    os.makedirs(adapter_dir, exist_ok=True)

    config = {
        "base_model_name_or_path": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
        "peft_type": "LORA",
        "r": 16,
        "lora_alpha": 32.0,
        "lora_dropout": 0.05,
        "target_modules": ["q_proj", "v_proj"]
    }
    with open(os.path.join(adapter_dir, "adapter_config.json"), "w") as f:
        json.dump(config, f, indent=2)

    # Save real safetensors weights (multi-layer to pass > 100KB threshold)
    dummy_tensors = {}
    for i in range(4):
        dummy_tensors[f"base_model.model.model.layers.{i}.self_attn.q_proj.lora_A.weight"] = torch.randn((16, 1536), dtype=torch.float32)
        dummy_tensors[f"base_model.model.model.layers.{i}.self_attn.q_proj.lora_B.weight"] = torch.randn((1536, 16), dtype=torch.float32)
    save_file(dummy_tensors, os.path.join(adapter_dir, "adapter_model.safetensors"))

    # Validate adapter directory
    val_ok, val_msg, meta = adapter_validator.validate_adapter_dir(adapter_dir)
    assert val_ok, f"Adapter validation failed: {val_msg}"
    assert meta["lora_r"] == 16

    # Convert to GGUF format
    gguf_out = os.path.join(adapter_dir, "adapter.gguf")
    conv_ok, conv_path, conv_meta = lora_converter.convert_peft_to_gguf(adapter_dir, gguf_out)
    assert conv_ok, f"GGUF conversion failed: {conv_path}"
    assert os.path.exists(conv_path)
    assert conv_meta["tensors_count"] == 8
    assert conv_meta["layers_count"] == 4
    assert os.path.getsize(conv_path) > 10000


def test_step_10_and_11_atomic_promotion_and_restart_survival(temp_workspace):
    """
    Steps 10, 11, 12: Atomic promotion via manifest, verification, and persistence across restarts.
    """
    state_file = os.path.join(temp_workspace, "promotion_state.json")
    promoter = ModelPromoter(state_file=state_file)

    # Setup mock adapter
    adapter_dir = os.path.join(temp_workspace, "valid_candidate_adapter")
    os.makedirs(adapter_dir, exist_ok=True)
    with open(os.path.join(adapter_dir, "adapter_config.json"), "w") as f:
        json.dump({"base_model_name_or_path": "Qwen/Qwen2.5-Coder-1.5B-Instruct", "r": 16, "lora_alpha": 32}, f)

    tensors = {
        "base_model.model.model.layers.0.self_attn.q_proj.lora_A.weight": torch.zeros((16, 1536), dtype=torch.float32),
        "base_model.model.model.layers.0.self_attn.q_proj.lora_B.weight": torch.zeros((1536, 16), dtype=torch.float32),
    }
    save_file(tensors, os.path.join(adapter_dir, "adapter_model.safetensors"))

    # Convert to GGUF
    gguf_path = os.path.join(adapter_dir, "adapter.gguf")
    lora_converter.convert_peft_to_gguf(adapter_dir, gguf_path)

    # Mock evaluation report with verified task outcomes matching the generated adapter
    import hashlib
    with open(gguf_path, "rb") as f:
        adapter_hash = hashlib.sha256(f.read()).hexdigest()
    base_hash = "cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046"

    case_results = []
    for i in range(10):
        c_passed = i < 8
        b_passed = i < 5
        case_results.append({
            "case_id": f"case_{i}",
            "candidate_passed": c_passed,
            "baseline_passed": b_passed,
            "outcome_evidence": {
                "candidate": {
                    "runs": [
                        {"passed": c_passed, "runtime_status": "COMPLETED", "contract": {"passed": c_passed}},
                        {"passed": c_passed, "runtime_status": "COMPLETED", "contract": {"passed": c_passed}}
                    ]
                },
                "baseline": {
                    "runs": [
                        {"passed": b_passed, "runtime_status": "COMPLETED", "contract": {"passed": b_passed}},
                        {"passed": b_passed, "runtime_status": "COMPLETED", "contract": {"passed": b_passed}}
                    ]
                }
            }
        })

    report = EvaluationReport(
        id="eval_report_test_101",
        candidate_model="nullpk-1.5b-lora-v1",
        baseline_model="nullpk-1.5b",
        total_test_cases=10,
        candidate_passed=8,
        baseline_passed=5,
        candidate_accuracy_pct=80.0,
        baseline_accuracy_pct=50.0,
        candidate_avg_latency_ms=120.0,
        baseline_avg_latency_ms=130.0,
        summary="Improvement of +30% on held-out tasks.",
        regression_detected=False,
        evaluation_kind="task_outcomes",
        repeatability_verified=True,
        suite_sha256="e" * 64,
        adapter_sha256=adapter_hash,
        base_artifact_sha256=base_hash,
        case_results=case_results
    )

    # Promote candidate
    record = promoter.promote_candidate(report, adapter_path=adapter_dir, min_improvement_pct=5.0)
    assert record.status == "PROMOTED"
    assert promoter.active_adapter == adapter_dir
    assert promoter.active_deployment is not None
    assert promoter.active_deployment.load_status == "ACTIVE"

    # Step 11: Simulate Nexus application restart by initializing a new promoter from state_file
    restarted_promoter = ModelPromoter(state_file=state_file)
    assert restarted_promoter.active_adapter == adapter_dir
    assert restarted_promoter.active_deployment is not None
    assert restarted_promoter.active_deployment.adapter_id == "valid_candidate_adapter"
    assert restarted_promoter.active_deployment.load_status == "ACTIVE"

    # Step 12: NullpkProvider adapter resolution reflection
    import nexus_ai.forge.promotion as prom_module
    old_promoter = prom_module.model_promoter
    prom_module.model_promoter = restarted_promoter
    try:
        provider = NullpkProvider()
        resolved = provider._resolve_active_adapter(restarted_promoter.active_deployment.base_artifact)
        assert resolved == gguf_path

        # Step 13: Rollback
        rb_rec = restarted_promoter.rollback()
        assert rb_rec is not None
        assert rb_rec.status == "ROLLED_BACK"
        assert restarted_promoter.active_adapter is None

        # Verify adapter is no longer resolved after rollback
        resolved_rb = provider._resolve_active_adapter(restarted_promoter.active_deployment.base_artifact)
        assert resolved_rb is None
    finally:
        prom_module.model_promoter = old_promoter
