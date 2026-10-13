# Nexus AI OS Installation Guide

## 1. System Requirements
- **OS:** Windows 10/11 (64-bit), macOS 12+, or Ubuntu 22.04+
- **Memory:** Minimum 8 GB RAM; 16 GB+ recommended (32 GB for concurrent QLoRA fine-tuning)
- **GPU:** Optional for cloud-only; NVIDIA RTX 3060/4060 (6 GB+ VRAM) recommended for local GGUF/QLoRA

## 2. Prerequisites
- **Node.js:** v18+ & `pnpm` (`npm install -g pnpm`)
- **Rust:** v1.75+ (`rustup default stable`)
- **Python:** Python 3.10 or 3.11 with `pip` and virtual environment support

## 3. Setup Instructions

### A. Clone and Setup Dependencies
```bash
git clone https://github.com/naqashafzal/Nexus.git
cd Nexus
pnpm install
```

### B. Python AI Core Setup
```bash
cd services/ai-core
python -m venv venv
# On Windows:
venv\Scripts\activate
# On Unix:
source venv/bin/activate

pip install -r requirements.txt
```

### C. Run Development Environment
From the repository root:
```bash
# Terminal 1: Python AI Core
cd services/ai-core
venv\Scripts\python.exe run.py

# Terminal 2: Tauri Desktop Application
cd apps/desktop
pnpm tauri dev
```

### D. Run Automated Test Suite
```bash
cd Nexus
services\ai-core\venv\Scripts\python.exe -m pytest tests/
```
