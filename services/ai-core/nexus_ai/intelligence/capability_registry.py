import os
import shutil
import logging
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.intelligence.capabilities")

class ModelCapabilityProfile(BaseModel):
    model_id: str
    name: str
    provider_id: str
    is_local: bool = False
    context_window: int = 4096
    supports_tools: bool = True
    supports_vision: bool = False
    supports_audio: bool = False
    supports_structured_output: bool = True
    min_vram_gb: float = 0.0
    min_ram_gb: float = 2.0
    cost_per_1k_input: float = 0.0
    cost_per_1k_output: float = 0.0
    observed_latency_ms: float = 0.0
    reliability_score: float = 1.0 # 0.0 to 1.0
    weights_path: Optional[str] = None
    weights_present: bool = True

class HardwareProfile(BaseModel):
    has_gpu: bool = False
    gpu_name: Optional[str] = None
    vram_total_gb: float = 0.0
    vram_available_gb: float = 0.0
    ram_total_gb: float = 16.0
    ram_available_gb: float = 8.0
    cpu_cores: int = 4

class HardwareDetector:
    @staticmethod
    def detect() -> HardwareProfile:
        total_ram = 16.0
        avail_ram = 8.0
        try:
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            total_ram = round(stat.ullTotalPhys / (1024**3), 2)
            avail_ram = round(stat.ullAvailPhys / (1024**3), 2)
        except Exception:
            pass

        cpu_count = os.cpu_count() or 4

        has_gpu = False
        gpu_name = None
        vram_total = 0.0
        vram_avail = 0.0

        # Try torch cuda detection if torch installed
        try:
            import torch
            if torch.cuda.is_available():
                has_gpu = True
                gpu_name = torch.cuda.get_device_name(0)
                vram_total = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2)
                vram_avail = round(torch.cuda.mem_get_info()[0] / (1024**3), 2)
        except Exception:
            pass

        return HardwareProfile(
            has_gpu=has_gpu,
            gpu_name=gpu_name,
            vram_total_gb=vram_total,
            vram_available_gb=vram_avail,
            ram_total_gb=total_ram,
            ram_available_gb=avail_ram,
            cpu_cores=cpu_count
        )

class CapabilityRegistry:
    def __init__(self, models_dir: Optional[str] = None):
        if not models_dir:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.models_dir = os.path.abspath(os.path.join(base_dir, "..", "..", "models"))
        else:
            self.models_dir = models_dir

        self.hardware = HardwareDetector.detect()
        self._profiles: Dict[str, ModelCapabilityProfile] = {}
        self._register_default_profiles()
        self.discover_local_weights()

    def _register_default_profiles(self):
        # 1. Nullpk 1.5B Local Foundation
        self.register(ModelCapabilityProfile(
            model_id="nullpk-1.5b",
            name="Nullpk 1.5B (Local Foundation)",
            provider_id="nullpk",
            is_local=True,
            context_window=32768,
            supports_tools=True,
            supports_vision=False,
            supports_structured_output=True,
            min_vram_gb=1.2,
            min_ram_gb=1.2,
            cost_per_1k_input=0.0,
            cost_per_1k_output=0.0,
            reliability_score=0.95
        ))

        # 2. Nullpk 3B Local
        self.register(ModelCapabilityProfile(
            model_id="nullpk-3b",
            name="Nullpk 3B (Multimodal Coder)",
            provider_id="nullpk",
            is_local=True,
            context_window=32768,
            supports_tools=True,
            supports_vision=True,
            supports_structured_output=True,
            min_vram_gb=2.8,
            min_ram_gb=5.0,
            cost_per_1k_input=0.0,
            cost_per_1k_output=0.0,
            reliability_score=0.95
        ))

        # 3. Frontier Cloud Teachers
        self.register(ModelCapabilityProfile(
            model_id="claude-3-7-sonnet",
            name="Claude 3.7 Sonnet (Anthropic)",
            provider_id="claude",
            is_local=False,
            context_window=200000,
            supports_tools=True,
            supports_vision=True,
            supports_audio=False,
            supports_structured_output=True,
            cost_per_1k_input=0.003,
            cost_per_1k_output=0.015,
            reliability_score=0.99
        ))

        self.register(ModelCapabilityProfile(
            model_id="gpt-4o",
            name="GPT-4o (OpenAI)",
            provider_id="openai",
            is_local=False,
            context_window=128000,
            supports_tools=True,
            supports_vision=True,
            supports_audio=True,
            supports_structured_output=True,
            cost_per_1k_input=0.0025,
            cost_per_1k_output=0.010,
            reliability_score=0.98
        ))

        self.register(ModelCapabilityProfile(
            model_id="gemini-2.5-pro",
            name="Google Gemini 2.5 Pro",
            provider_id="gemini",
            is_local=False,
            context_window=1000000,
            supports_tools=True,
            supports_vision=True,
            supports_audio=True,
            supports_structured_output=True,
            cost_per_1k_input=0.00125,
            cost_per_1k_output=0.005,
            reliability_score=0.97
        ))

    def register(self, profile: ModelCapabilityProfile):
        self._profiles[profile.model_id] = profile

    def get_profile(self, model_id: str) -> Optional[ModelCapabilityProfile]:
        return self._profiles.get(model_id)

    def list_profiles(self) -> List[ModelCapabilityProfile]:
        return list(self._profiles.values())

    def discover_local_weights(self):
        """Scan models directory for GGUF weights and update availability."""
        if not os.path.exists(self.models_dir):
            return

        for fname in os.listdir(self.models_dir):
            if fname.endswith(".gguf"):
                full_path = os.path.join(self.models_dir, fname)
                base_name = fname.replace(".gguf", "")
                size_mb = os.path.getsize(full_path) / (1024**2)
                
                # Check if matching profile exists, or create new one
                profile = self._profiles.get(base_name)
                if profile:
                    profile.weights_path = full_path
                    profile.weights_present = True
                else:
                    self.register(ModelCapabilityProfile(
                        model_id=base_name,
                        name=f"Local GGUF: {base_name} ({round(size_mb)}MB)",
                        provider_id="nullpk",
                        is_local=True,
                        context_window=32768,
                        supports_tools=True,
                        weights_path=full_path,
                        weights_present=True,
                        min_ram_gb=round(size_mb / 1024 * 1.5, 1)
                    ))

    def is_hardware_feasible(self, model_id: str) -> bool:
        """Validate if current machine RAM/VRAM can support loading the model."""
        profile = self.get_profile(model_id)
        if not profile or not profile.is_local:
            return True # Cloud models have no local hardware restriction

        import time
        now = time.time()
        if not hasattr(self, "_hw_last_checked") or (now - self._hw_last_checked) > 60.0 or not getattr(self, "hardware", None):
            self.hardware = HardwareDetector.detect()
            self._hw_last_checked = now
        # If GPU exists, check VRAM
        if self.hardware.has_gpu and self.hardware.vram_available_gb >= profile.min_vram_gb:
            return True
        # Check system RAM capacity
        if self.hardware.ram_available_gb >= profile.min_ram_gb or self.hardware.ram_total_gb >= (profile.min_ram_gb * 2):
            return True

        return False

# Global singleton
capability_registry = CapabilityRegistry()
