import os
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("nexus.forge.hardware_planner")

class HardwarePlanner:
    """
    Inspects physical execution environment, available CUDA devices, VRAM, and RAM
    to produce realistic feasibility assessments and QLoRA training parameters.
    """
    def __init__(self):
        pass

    def inspect_hardware(self) -> Dict[str, Any]:
        info: Dict[str, Any] = {
            "has_torch": False,
            "cuda_available": False,
            "device_name": "CPU",
            "vram_total_gb": 0.0,
            "vram_allocated_gb": 0.0,
            "vram_peak_gb": 0.0,
            "recommended_quantization": "fp16",
            "supported_models": ["1.5b", "3b"]
        }

        try:
            import torch
            info["has_torch"] = True
            if torch.cuda.is_available():
                info["cuda_available"] = True
                info["device_name"] = torch.cuda.get_device_name(0)
                total_bytes = torch.cuda.get_device_properties(0).total_memory
                info["vram_total_gb"] = round(total_bytes / (1024 ** 3), 2)
                info["vram_allocated_gb"] = round(torch.cuda.memory_allocated(0) / (1024 ** 3), 2)
                info["vram_peak_gb"] = round(torch.cuda.max_memory_allocated(0) / (1024 ** 3), 2)

                # Check if 4-bit NF4 is feasible
                try:
                    import bitsandbytes
                    info["recommended_quantization"] = "4bit_nf4"
                except ImportError:
                    info["recommended_quantization"] = "fp16"

                if info["vram_total_gb"] >= 16.0:
                    info["supported_models"] = ["1.5b", "3b", "7b", "8b"]
                elif info["vram_total_gb"] >= 8.0:
                    info["supported_models"] = ["1.5b", "3b", "7b (with 4-bit)"]
                else:
                    info["supported_models"] = ["1.5b (4-bit)"]
        except ImportError:
            pass

        return info

    def plan_training_hyperparameters(
        self,
        base_model: str,
        user_batch_size: Optional[int] = None
    ) -> Dict[str, Any]:
        hw = self.inspect_hardware()
        vram = hw.get("vram_total_gb", 0.0)

        # Default conservative plan for consumer desktop (e.g. RTX 4060 8GB)
        if vram >= 8.0:
            micro_batch = user_batch_size or 1
            grad_accum = 4
            use_4bit = hw.get("recommended_quantization") == "4bit_nf4"
        else:
            micro_batch = 1
            grad_accum = 8
            use_4bit = False

        return {
            "micro_batch_size": micro_batch,
            "gradient_accumulation_steps": grad_accum,
            "load_in_4bit": use_4bit,
            "device": "cuda:0" if hw["cuda_available"] else "cpu",
            "hardware_feasible": hw["cuda_available"] or hw["has_torch"]
        }

# Global singleton planner
hardware_planner = HardwarePlanner()
