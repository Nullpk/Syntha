import os
import sys
import platform
import subprocess
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("nexus.hardware")

_cached_hardware_info: Optional[Dict[str, Any]] = None

def get_hardware_info(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Dynamically inspects the host hardware environment to detect the actual GPU,
    available VRAM, compute capability, and acceleration engine.
    Never relies on hardcoded GPU models.
    """
    global _cached_hardware_info
    if _cached_hardware_info is not None and not force_refresh:
        return _cached_hardware_info

    info = {
        "gpu_available": False,
        "gpu_name": "CPU Only",
        "gpu_short_name": "CPU",
        "vram_mb": 0,
        "cuda_version": "N/A",
        "engine": "Embedded llama.cpp (CPU)",
        "detection_source": "CPU"
    }

    # 1. Try PyTorch CUDA Detection (Highest accuracy for active ML compute)
    try:
        import torch
        if torch.cuda.is_available():
            dev_name = torch.cuda.get_device_name(0).strip()
            total_bytes = torch.cuda.get_device_properties(0).total_memory
            vram_mb = round(total_bytes / (1024 ** 2))
            info["gpu_available"] = True
            info["gpu_name"] = dev_name
            info["vram_mb"] = vram_mb
            info["cuda_version"] = torch.version.cuda or "CUDA"
            info["detection_source"] = "PyTorch CUDA"
    except Exception:
        pass

    # 2. Try nvidia-smi CLI (Direct NVIDIA driver query)
    if not info["gpu_available"]:
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
                stderr=subprocess.DEVNULL
            ).decode().strip()
            if out:
                first_line = out.split("\n")[0]
                parts = [p.strip() for p in first_line.split(",")]
                if len(parts) >= 2:
                    info["gpu_available"] = True
                    info["gpu_name"] = parts[0]
                    info["vram_mb"] = int(parts[1]) if parts[1].isdigit() else 0
                    if len(parts) >= 3:
                        info["cuda_version"] = f"Driver {parts[2]}"
                    info["detection_source"] = "nvidia-smi"
        except Exception:
            pass

    # 3. Try Windows CIM/WMI (Universal Windows hardware query for AMD/Intel/NVIDIA)
    if not info["gpu_available"] and sys.platform == "win32":
        try:
            cmd = "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name"
            out = subprocess.check_output(["powershell", "-NoProfile", "-Command", cmd], stderr=subprocess.DEVNULL).decode().strip()
            gpus = [g.strip() for g in out.splitlines() if g.strip() and "virtual" not in g.lower() and "basic" not in g.lower()]
            discrete = [g for g in gpus if any(k in g.lower() for k in ("nvidia", "geforce", "rtx", "gtx", "quadro", "radeon", "arc"))]
            detected = discrete[0] if discrete else (gpus[0] if gpus else None)
            if detected:
                info["gpu_available"] = True
                info["gpu_name"] = detected
                info["detection_source"] = "Windows CIM"
        except Exception:
            pass

    # Generate friendly short name for badges (e.g., "RTX 4060", "RTX 3080", "Apple M3", "CPU")
    full_name = info["gpu_name"]
    short_name = full_name
    for prefix in ["NVIDIA GeForce ", "NVIDIA ", "AMD Radeon ", "Intel(R) "]:
        if short_name.startswith(prefix):
            short_name = short_name[len(prefix):]
    # Clean up common suffixes
    short_name = short_name.replace(" Laptop GPU", "").strip()
    info["gpu_short_name"] = short_name if info["gpu_available"] else "CPU"

    # Check llama.cpp GPU offload support if available
    try:
        from llama_cpp import llama_supports_gpu_offload
        if llama_supports_gpu_offload() and info["gpu_available"]:
            info["engine"] = "Embedded llama.cpp (CUDA GPU)"
        else:
            info["engine"] = "Embedded llama.cpp (CPU)"
    except Exception:
        info["engine"] = "Native Engine (CPU Fallback)"

    _cached_hardware_info = info
    return info

hardware_detector = get_hardware_info()
