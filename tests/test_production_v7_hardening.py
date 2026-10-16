import os
import sys
import pytest
import tempfile
import shutil

# Ensure services/ai-core is on sys.path
ai_core_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "ai-core"))
if ai_core_dir not in sys.path:
    sys.path.insert(0, ai_core_dir)

from nexus_ai.security.sandbox import IsolatedCodeSandbox
from nexus_ai.agent.verifier import OutcomeVerifier, VerificationStatus
from nexus_ai.forge.promotion import ModelPromoter, SmokeTestStatus, PromotionRecord
from nexus_ai.forge.evaluator import EvaluationReport
from nexus_ai.forge.lora_converter import LoRAAdapterConverter
from nexus_ai.providers.nullpk_provider import NullpkProvider
from nexus_ai.providers.base import ChatRequest, ChatMessage

@pytest.fixture
def temp_dir():
    d = tempfile.mkdtemp(prefix="nexus_v7_hardening_")
    yield d
    shutil.rmtree(d, ignore_errors=True)

def test_sandbox_ast_blocks_prohibited_modules():
    sandbox = IsolatedCodeSandbox()
    
    # 1. Subprocess import
    bad_code_1 = "import subprocess\nsubprocess.run(['dir'])"
    ok1, err1 = sandbox.execute_and_verify(bad_code_1)
    assert not ok1
    assert "Security Policy Violation" in (err1 or "")

    # 2. Ctypes import
    bad_code_2 = "import ctypes\nctypes.windll.kernel32.ExitProcess(0)"
    ok2, err2 = sandbox.execute_and_verify(bad_code_2)
    assert not ok2
    assert "Security Policy Violation" in (err2 or "")

    # 3. Builtin eval execution
    bad_code_3 = "eval('__import__(\"os\").system(\"calc\")')"
    ok3, err3 = sandbox.execute_and_verify(bad_code_3)
    assert not ok3
    assert "prohibited in isolated sandbox" in (err3 or "")

    # 4. Safe mathematical code executes cleanly
    safe_code = "print(sum([x * 2 for x in range(5)]))"
    ok4, err4 = sandbox.execute_and_verify(safe_code)
    assert ok4
    assert err4 is None

def test_verifier_fail_closed_workspace_boundaries(temp_dir):
    verifier = OutcomeVerifier()
    
    # Target file strictly outside workspace
    outside_file = os.path.abspath(os.path.join(temp_dir, "..", "outside_secret.txt"))
    with open(outside_file, "w") as f:
        f.write("secret data")
        
    try:
        steps = [{
            "tool": "write_file",
            "parameters": {"path": outside_file, "content": "secret data"},
            "output": "File written successfully",
            "success": True
        }]
        res = verifier.verify_trajectory_steps(steps, workspace_root=temp_dir)
        assert res["verified"] is False
        assert res["status"] == VerificationStatus.VERIFIED_FAILURE
        assert "Security boundary violation" in res["evidence"]
    finally:
        if os.path.exists(outside_file):
            os.remove(outside_file)

def test_verifier_detects_syntax_failure(temp_dir):
    verifier = OutcomeVerifier()
    bad_py = os.path.join(temp_dir, "bad.py")
    with open(bad_py, "w") as f:
        f.write("def broken_syntax(:\n    pass\n")

    steps = [{
        "tool": "write_file",
        "parameters": {"path": bad_py},
        "output": "File created",
        "success": True
    }]
    res = verifier.verify_trajectory_steps(steps, workspace_root=temp_dir)
    assert res["verified"] is False
    assert res["status"] == VerificationStatus.VERIFIED_FAILURE
    assert "Python syntax error" in res["evidence"]

def test_promotion_gates_on_smoke_test(temp_dir):
    state_file = os.path.join(temp_dir, "promo_state.json")
    promoter = ModelPromoter(state_file=state_file)
    
    report = EvaluationReport(
        id="eval_101",
        candidate_model="cand-1",
        baseline_model="base-1",
        total_test_cases=16,
        candidate_passed=16,
        candidate_accuracy_pct=100.0,
        baseline_passed=10,
        baseline_accuracy_pct=62.5,
        candidate_avg_latency_ms=120.0,
        baseline_avg_latency_ms=130.0,
        regression_detected=False,
        summary="Candidate improved accuracy without regressions"
    )

    # 1. Nonexistent adapter fails smoke test with NOT_RUN -> Rejected
    rec_not_run = promoter.promote_candidate(report, adapter_path=os.path.join(temp_dir, "nonexistent"))
    assert "REJECTED" in rec_not_run.status

    # 2. Regression detected -> Rejected immediately
    with open(os.path.join(temp_dir, "adapter_config.json"), "w") as f:
        f.write('{"base_model_name_or_path": "Qwen/Qwen2.5-Coder-1.5B"}')
    import torch
    from safetensors.torch import save_file
    dummy_tensors = {
        "base_model.model.model.layers.0.self_attn.q_proj.lora_A.weight": torch.zeros((16, 1536), dtype=torch.float32),
        "base_model.model.model.layers.0.self_attn.q_proj.lora_B.weight": torch.zeros((1536, 16), dtype=torch.float32),
    }
    save_file(dummy_tensors, os.path.join(temp_dir, "adapter_model.safetensors"))

    report_regressed = report.model_copy(update={"regression_detected": True, "candidate_accuracy_pct": 50.0})
    rec_regressed = promoter.promote_candidate(report_regressed, adapter_path=temp_dir)
    assert "REJECTED" in rec_regressed.status
    assert "regression" in rec_regressed.status.lower()

def test_lora_converter_architecture_detection():
    converter = LoRAAdapterConverter()
    assert converter.detect_architecture({"base_model_name_or_path": "Qwen/Qwen2.5-Coder-1.5B"}) == "qwen2"
    assert converter.detect_architecture({"base_model_name_or_path": "meta-llama/Llama-3-8B"}) == "llama"
    assert converter.detect_architecture({"base_model_name_or_path": "mistralai/Mistral-7B-v0.1"}) == "llama"
    assert converter.detect_architecture({"base_model_name_or_path": "google/gemma-2-2b"}) == "gemma"

@pytest.mark.asyncio
async def test_nullpk_token_estimation_no_fake_metrics():
    provider = NullpkProvider()
    req = ChatRequest(
        model="nullpk-1.5b",
        messages=[ChatMessage(role="user", content="Hello Nexus, please summarize this document.")]
    )
    resp = await provider.chat(req)
    assert resp is not None
    assert resp.usage is not None
    assert "prompt_tokens" in resp.usage
    assert "completion_tokens" in resp.usage
    assert "total_tokens" in resp.usage
    assert resp.usage["total_tokens"] == resp.usage["prompt_tokens"] + resp.usage["completion_tokens"]
    # Check that estimated flag is explicitly boolean (True if notice fallback, False if real engine measurement)
    assert isinstance(resp.usage.get("estimated"), bool)
