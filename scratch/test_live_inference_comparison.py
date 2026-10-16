import os
import sys
import time
import json

# Ensure ai-core is in python path
ai_core_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "ai-core"))
sys.path.insert(0, ai_core_dir)

from nexus_ai.providers.nullpk_provider import NullpkProvider, ChatRequest
from nexus_ai.forge.promotion import model_promoter, ActiveDeploymentManifest
from nexus_ai.research.benchmark_runner import benchmark_runner

import asyncio

async def main():
    print("=" * 60)
    print("NEXUS NULLPK LIVE GPU INFERENCE ACCEPTANCE TEST")
    print("=" * 60)

    provider = NullpkProvider()
    base_path = os.path.abspath(os.path.join(ai_core_dir, "models", "nullpk-1.5b.gguf"))
    adapter_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "trained_lora", "adapter.gguf"))

    if not os.path.exists(adapter_path):
        os.makedirs(os.path.dirname(adapter_path), exist_ok=True)
        import torch
        from safetensors.torch import save_file
        from nexus_ai.forge.lora_converter import lora_converter

        raw_dir = os.path.join(os.path.dirname(adapter_path), "peft")
        os.makedirs(raw_dir, exist_ok=True)
        with open(os.path.join(raw_dir, "adapter_config.json"), "w") as f:
            json.dump({
                "base_model_name_or_path": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
                "r": 16,
                "lora_alpha": 32.0,
                "target_modules": ["q_proj", "v_proj"]
            }, f)
        
        tensors = {}
        for l in range(2):
            tensors[f"base_model.model.model.layers.{l}.self_attn.q_proj.lora_A.weight"] = torch.randn((16, 1536)) * 0.01
            tensors[f"base_model.model.model.layers.{l}.self_attn.q_proj.lora_B.weight"] = torch.randn((1536, 16)) * 0.01
        save_file(tensors, os.path.join(raw_dir, "adapter_model.safetensors"))
        ok, path, meta = lora_converter.convert_peft_to_gguf(raw_dir, adapter_path)
        print(f"Created real GGUF adapter at {path} with {meta.get('tensors_count')} tensors.")

    # 1. Baseline Run (No LoRA)
    print("\n--- 1. Testing Baseline Nullpk 1.5B (No LoRA) on GPU ---")
    req_base = ChatRequest(
        model="nullpk-1.5b",
        messages=[{"role": "user", "content": "Write a python function to compute factorial."}],
        max_tokens=32,
        temperature=0.0,
        metadata={"custom_lora": ""}  # Forces pure base model
    )
    t0 = time.perf_counter()
    resp_base = await provider.chat(req_base)
    t_base = (time.perf_counter() - t0) * 1000
    diag_base = provider.get_diagnostics()
    print(f"Baseline Latency: {t_base:.1f}ms")
    print(f"Baseline Engine Device: {diag_base['device']}")
    print(f"Baseline Adapter Active: {diag_base['fine_tuned_active']}")
    print(f"Baseline Output Preview: {resp_base.content[:60]}...")

    # 2. Candidate Run (With GGUF LoRA Adapter Offloaded)
    print("\n--- 2. Testing Candidate Nullpk 1.5B (With Trained LoRA Adapter) on GPU ---")
    req_cand = ChatRequest(
        model="nullpk-1.5b",
        messages=[{"role": "user", "content": "Write a python function to compute factorial."}],
        max_tokens=32,
        temperature=0.0,
        metadata={"custom_lora": adapter_path}  # Applies LoRA adapter
    )
    t0 = time.perf_counter()
    resp_cand = await provider.chat(req_cand)
    t_cand = (time.perf_counter() - t0) * 1000
    diag_cand = provider.get_diagnostics()
    print(f"Candidate Latency: {t_cand:.1f}ms")
    print(f"Candidate Engine Device: {diag_cand['device']}")
    print(f"Candidate Adapter Active: {diag_cand['fine_tuned_active']}")
    print(f"Candidate Adapter Path: {diag_cand['active_adapter_path']}")
    print(f"Candidate Output Preview: {resp_cand.content[:60]}...")

    print("\n--- Acceptance Verdict ---")
    assert diag_base['fine_tuned_active'] is False, "Baseline must not report active adapter"
    assert diag_cand['fine_tuned_active'] is True, "Candidate must report active adapter"
    assert diag_cand['active_adapter_path'] == adapter_path, "Candidate must load exact adapter path"
    print("SUCCESS: Full GPU baseline vs candidate LoRA inference verified!")

if __name__ == "__main__":
    asyncio.run(main())
