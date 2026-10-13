# Known Limitations & External Dependencies

Per Rule 1.2 of the Master Engineering Specification, this document explicitly lists capabilities that depend on optional external software, hardware thresholds, or external cloud keys:

## 1. Local Fine-Tuning Hardware Limits
- **GPU VRAM:** Training QLoRA adapters locally requires an NVIDIA GPU with at least 6 GB VRAM for 1.5B/3B models and 12 GB+ VRAM for 7B/8B models.
- **CPU Fallback:** While local inference can fall back to CPU, QLoRA fine-tuning on CPU is computationally infeasible and requires dedicated CUDA acceleration.

## 2. External Application Integrations
- **Autodesk Fusion 360:** Modeling commands require Autodesk Fusion 360 to be actively running on the host system with the Nexus bridge add-in loaded on `127.0.0.1:44000`. If Fusion 360 is closed, the tool returns an explicit offline status.
- **FreeCAD:** Headless batch execution requires `freecadcmd` to be installed on the system PATH or standard installation directory.
- **WebRTC Audio Transport:** Full peer-to-peer WebRTC streaming requires the optional `aiortc` package. If omitted, Nexus routes real-time audio through high-efficiency WebSocket PCM streaming.
- **Cloud Providers:** External inference (OpenAI, Anthropic Claude, Google Gemini) requires valid user-provided API keys in Settings. When offline or without keys, the system operates exclusively using local models.
