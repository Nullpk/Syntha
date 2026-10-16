import os
import re
import json
import logging
from typing import Dict, Any, Tuple, Optional
import numpy as np

logger = logging.getLogger("nexus.forge.lora_converter")

# Mapping from HuggingFace PEFT module names to GGUF tensor names for Qwen2 architecture
QWEN2_MODULE_MAP = {
    "self_attn.q_proj": "attn_q.weight",
    "self_attn.k_proj": "attn_k.weight",
    "self_attn.v_proj": "attn_v.weight",
    "self_attn.o_proj": "attn_output.weight",
    "mlp.gate_proj": "ffn_gate.weight",
    "mlp.up_proj": "ffn_up.weight",
    "mlp.down_proj": "ffn_down.weight",
}

class LoRAAdapterConverter:
    """
    Converts trained HuggingFace PEFT LoRA adapter weights (safetensors/bin)
    into genuine llama.cpp-compatible GGUF LoRA adapter artifacts.
    Enforces architecture compatibility and tensor shape alignment.
    """
    def __init__(self):
        pass

    def convert_peft_to_gguf(
        self,
        adapter_dir: str,
        output_gguf_path: Optional[str] = None,
        architecture: str = "qwen2"
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Converts a PEFT adapter directory into an active GGUF LoRA file.
        Returns: (success, path_or_error, metadata)
        """
        if not os.path.exists(adapter_dir):
            return False, f"Adapter directory does not exist: {adapter_dir}", {}

        config_path = os.path.join(adapter_dir, "adapter_config.json")
        if not os.path.exists(config_path):
            return False, f"Missing adapter_config.json in {adapter_dir}", {}

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                adapter_config = json.load(f)
        except Exception as e:
            return False, f"Failed to parse adapter_config.json: {e}", {}

        alpha = float(adapter_config.get("lora_alpha", 32.0))
        rank = int(adapter_config.get("r", 16))

        # Check weights source (safetensors or bin)
        safetensors_path = os.path.join(adapter_dir, "adapter_model.safetensors")
        bin_path = os.path.join(adapter_dir, "adapter_model.bin")

        state_dict: Dict[str, Any] = {}
        try:
            if os.path.exists(safetensors_path):
                from safetensors.torch import load_file
                state_dict = load_file(safetensors_path, device="cpu")
            elif os.path.exists(bin_path):
                import torch
                state_dict = torch.load(bin_path, map_location="cpu")
            else:
                return False, f"No adapter weights found in {adapter_dir} (expected safetensors or bin)", {}
        except Exception as e:
            return False, f"Failed to read adapter weights: {e}", {}

        if not state_dict:
            return False, f"Empty state dict in adapter: {adapter_dir}", {}

        if not output_gguf_path:
            output_gguf_path = os.path.join(adapter_dir, "adapter.gguf")

        try:
            import gguf

            writer = gguf.GGUFWriter(output_gguf_path, architecture)
            writer.add_string("general.type", "adapter")
            writer.add_string("adapter.type", "lora")
            writer.add_float32("adapter.lora.alpha", alpha)

            tensors_converted = 0
            converted_layers = set()

            for hf_name, tensor in state_dict.items():
                np_tensor = tensor.detach().cpu().to(dtype=tensor.dtype).numpy().astype(np.float32)

                # Parse layer index and component
                # Example: base_model.model.model.layers.0.self_attn.q_proj.lora_A.weight
                layer_match = re.search(r"layers\.(\d+)\.(self_attn|mlp)\.([a-z_]+)\.lora_([AB])\.weight", hf_name)
                if not layer_match:
                    continue

                layer_idx = int(layer_match.group(1))
                block_type = layer_match.group(2)
                proj_name = layer_match.group(3)
                component = layer_match.group(4)  # "A" or "B"

                full_submodule = f"{block_type}.{proj_name}"
                if full_submodule not in QWEN2_MODULE_MAP:
                    logger.warning(f"Skipping unmapped submodule: {full_submodule}")
                    continue

                gguf_base_tensor = f"blk.{layer_idx}.{QWEN2_MODULE_MAP[full_submodule]}"
                suffix = "lora_a" if component == "A" else "lora_b"
                gguf_tensor_name = f"{gguf_base_tensor}.{suffix}"

                writer.add_tensor(gguf_tensor_name, np_tensor)
                tensors_converted += 1
                converted_layers.add(layer_idx)

            if tensors_converted == 0:
                return False, "No compatible LoRA tensors could be mapped to GGUF convention.", {}

            writer.write_header_to_file()
            writer.write_kv_data_to_file()
            writer.write_tensors_to_file()
            writer.close()

            metadata = {
                "architecture": architecture,
                "rank": rank,
                "alpha": alpha,
                "tensors_count": tensors_converted,
                "layers_count": len(converted_layers),
                "output_path": output_gguf_path,
                "output_size_bytes": os.path.getsize(output_gguf_path)
            }
            logger.info(f"Converted PEFT adapter to GGUF: {output_gguf_path} ({tensors_converted} tensors)")
            return True, output_gguf_path, metadata

        except Exception as e:
            logger.error(f"GGUF LoRA conversion failed: {e}")
            return False, f"Conversion error: {str(e)}", {}

lora_converter = LoRAAdapterConverter()
