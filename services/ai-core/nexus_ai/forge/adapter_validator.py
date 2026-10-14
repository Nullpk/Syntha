import os
import json
import logging
from typing import Dict, Any, Tuple

logger = logging.getLogger("nexus.forge.adapter_validator")

class AdapterValidator:
    """
    Verifies that a fine-tuned LoRA adapter consists of legitimate, loadable model weights
    and conforms to PEFT / safetensors standards.
    """
    def __init__(self):
        pass

    def validate_adapter_dir(self, adapter_dir: str) -> Tuple[bool, str, Dict[str, Any]]:
        if not os.path.isdir(adapter_dir):
            return False, f"Directory does not exist: {adapter_dir}", {}

        # 1. Validate adapter_config.json
        cfg_path = os.path.join(adapter_dir, "adapter_config.json")
        if not os.path.exists(cfg_path):
            return False, "Missing 'adapter_config.json' in adapter directory.", {}

        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                config_data = json.load(f)
        except Exception as e:
            return False, f"Corrupted adapter_config.json: {e}", {}

        if not isinstance(config_data, dict):
            return False, "adapter_config.json does not contain a valid JSON object.", {}

        # 2. Validate weights file (safetensors or bin)
        safetensors_path = os.path.join(adapter_dir, "adapter_model.safetensors")
        bin_path = os.path.join(adapter_dir, "adapter_model.bin")

        weights_file = safetensors_path if os.path.exists(safetensors_path) else (bin_path if os.path.exists(bin_path) else None)
        if not weights_file:
            return False, "No valid adapter weights file found (expected adapter_model.safetensors or adapter_model.bin).", config_data

        file_size = os.path.getsize(weights_file)
        # Real PEFT adapter weights for a 1.5B-3B model with rank 8-16 are at least several hundred kilobytes to several megabytes
        if file_size < 100 * 1024:
            return False, f"Adapter weights file is suspiciously small ({file_size} bytes). Real trained adapter weights must exceed 100 KB.", config_data

        # 3. Check for safetensors header structure if safetensors
        if weights_file.endswith(".safetensors"):
            try:
                with open(weights_file, "rb") as f:
                    header_len_bytes = f.read(8)
                    header_len = int.from_bytes(header_len_bytes, "little")
                    if header_len <= 0 or header_len > 10 * 1024 * 1024:
                        return False, "Invalid safetensors header length; corrupted weights.", config_data
                    header_bytes = f.read(header_len)
                    header_json = json.loads(header_bytes.decode("utf-8"))
                    # Must contain tensor descriptors (excluding metadata)
                    tensors = [k for k in header_json.keys() if k != "__metadata__"]
                    if not tensors:
                        return False, "Safetensors file contains no tensor weights.", config_data
            except Exception as e:
                # If safetensors library is present, verify via safetensors.torch
                try:
                    from safetensors import safe_open
                    with safe_open(weights_file, framework="pt") as f:
                        keys = list(f.keys())
                        if not keys:
                            return False, "No keys found in safetensors file.", config_data
                except Exception as sf_err:
                    return False, f"Failed to parse safetensors weights header: {sf_err}", config_data

        metadata = {
            "weights_file": os.path.basename(weights_file),
            "size_bytes": file_size,
            "base_model": config_data.get("base_model_name_or_path") or config_data.get("base_model"),
            "lora_r": config_data.get("r") or config_data.get("lora_r"),
            "lora_alpha": config_data.get("lora_alpha")
        }
        return True, "Valid loadable LoRA adapter verified.", metadata

# Global singleton validator
adapter_validator = AdapterValidator()
