# 🌌 Nexus AI Operating System

<div align="center">

![Tauri](https://img.shields.io/badge/Tauri-v2.0-24C8D8?style=for-the-badge&logo=tauri&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-2021-DEA584?style=for-the-badge&logo=rust&logoColor=black)
![License](https://img.shields.io/badge/License-Apache--2.0-blue?style=for-the-badge)

**A Self-Learning, Autonomous Personal AI Operating System with Native Hardware Distillation, Headless Tool Execution, and Minimal Hardware Footprint.**

[Features](#-key-features) • [Architecture](#-architecture) • [Prerequisites](#-prerequisites) • [Installation](#-installation-guide) • [Running the App](#-running-the-app) • [The Forge & Nullpk](#-the-forge--nullpk-engine)

</div>

---

## 📖 Overview

**Nexus AI OS** is a next-generation desktop intelligence platform. Built with **Tauri v2 (Rust)**, **React 19**, and a high-performance **FastAPI core**, Nexus gives you an autonomous personal agent that runs locally on your machine, controls real-world applications (Blender, Browsers, Shells), and continuously self-learns from your daily workflows.

At the center of Nexus is **Nullpk**, an ultra-lightweight local foundation model (1.5B–3B parameters) designed to run on consumer hardware (4GB–8GB RAM / CPU-only) while leveraging frontier models (**Claude 3.5 Sonnet** and **ChatGPT GPT-4o**) as teachers through autonomous distillation.

---

## ✨ Key Features

### 🧠 1. Nullpk Foundation Model & Continuous Self-Learning
* **Ultra-Lightweight Footprint:** Runs in ~1.5GB to 2.2GB RAM using 4-bit GGUF quantization. No expensive cloud GPUs required.
* **Autonomous Teacher-Student Loop:** When Nullpk encounters a task outside its parameters, it triggers `<CONSULT_TEACHER>`, consults Claude or ChatGPT, and logs the solution into **The Forge** (`distillation_pairs.jsonl`).
* **Instant Episodic Memory:** Solved tasks are immediately vectorized into the local ChromaDB store so Nullpk remembers the solution on the next prompt with zero training delay.
* **Offline Resilience:** Nullpk operates completely offline. If internet or API teachers are unavailable, it uses local neural weights, past trajectory cache, and autonomous self-correction loops.

### 🛠️ 2. Headless Tool & CAD Automation (Blender, Rhino, Shell)
* **Automated 3D Printing Pipeline:** Generates production-ready `.stl` and `.obj` meshes by executing headless Blender Python (`bpy`) scripts (`blender -b -P generate.py`).
* **Universal Model Context Protocol (MCP):** Acts as a central MCP Host. Install an MCP tool once in Nexus, and all models (Nullpk, Claude, GPT-4o, Gemini) gain access to it.
* **Native Browser Automation:** Uses Playwright/Puppeteer MCP to research live market trends, scrape datasheets, and extract online content.
* **System Computer Control:** Executes terminal commands and filesystem actions with native user authorization cards.

### 👁️ 3. Native Multimodal Vision Engine
* **Rust Desktop Screen Capture:** Built directly into the Tauri backend (`vision.rs`) to capture screen frames at configurable intervals.
* **Privacy Toggle:** Instant 1-click toggle in the top bar to enable or disable visual monitoring.
* **Visual Verification:** Renders preview images of 3D meshes in headless Blender and validates overhangs, adhesion, and geometry before 3D printing.

### 🎨 4. Notion-Styled Minimalist Desktop Interface
* **Clean Dark-Mode Aesthetics:** Distraction-free, typography-focused UI designed for deep productivity.
* **Inline Functional Views:** Seamlessly switch between **Chat**, **The Forge** (Telemetry & Distillation), **Workspace Projects**, **Agent Roster**, **MCP Server Connections**, and **System Settings**.
* **Omni Voice Mode:** Built-in audio recording and local Whisper speech-to-text integration.

---

## 🏗️ Architecture

```
                               ┌─────────────────────────────────────────┐
                               │         Nexus Desktop Frontend          │
                               │        (Tauri v2 + React 19 + TS)       │
                               └────────────────────┬────────────────────┘
                                                    │ (IPC / HTTP)
                               ┌────────────────────▼────────────────────┐
                               │           Nexus AI Core (FastAPI)       │
                               │           http://127.0.0.1:8000         │
                               └────────────────────┬────────────────────┘
                                                    │
         ┌──────────────────────────┼──────────────────────────┬──────────────────────────┐
         ▼                          ▼                          ▼                          ▼
┌──────────────────┐       ┌──────────────────┐       ┌──────────────────┐       ┌──────────────────┐
│  Router Engine   │       │    The Forge     │       │   MCP Manager    │       │   Vector Store   │
│ • Intent Routing │       │ • Distillation   │       │ • Blender Runner │       │ • ChromaDB RAG   │
│ • Teacher Hook   │       │ • Loss Telemetry │       │ • Browser MCP    │       │ • Instant Memory │
│ • Auto-Fallback  │       │ • Trajectory Log │       │ • Shell Control  │       │ • Document Index │
└────────┬─────────┘       └──────────────────┘       └──────────────────┘       └──────────────────┘
         │
         ├──────────────────────────────────────────────────────┐
         ▼                                                      ▼
┌──────────────────────────────┐              ┌───────────────────────────────────┐
│       Student Engine         │              │          Teacher Models           │
│  Nullpk Local (1.5B - 3B)    │◄──Distills───│  • Claude 3.5 Sonnet (API / CLI)  │
│  4-bit GGUF (~1.5GB RAM)     │              │  • ChatGPT GPT-4o (OpenAI API)    │
│  Runs 100% Offline           │              │  • Google Gemini 1.5 Pro          │
└──────────────────────────────┘              └───────────────────────────────────┘
```

---

## 📋 Prerequisites

Before installing, ensure you have the following installed on your system:

| Dependency | Minimum Version | Notes |
| :--- | :--- | :--- |
| **Node.js** | `v18.0.0+` | `v20+` or `v22+` recommended |
| **npm** | `v9.0.0+` | Comes bundled with Node.js |
| **Python** | `3.10+` / `3.11+` | Required for `nexus-ai-core` |
| **Rust & Cargo** | `1.75.0+` | Required for Tauri compilation |
| **C++ Build Tools** | VS Build Tools | Required on Windows for Rust/Tauri compilation |
| **Blender** *(Optional)*| `3.6+` or `4.0+` | Required for headless 3D CAD mesh generation |
| **Claude CLI** *(Optional)*| Latest | For subscription-based CLI execution without API keys |

---

## 🚀 Installation Guide

### Step 1: Clone the Repository
```bash
git clone https://github.com/your-username/nexus.git
cd nexus
```

### Step 2: Set Up Python AI Core Backend
Navigate to `services/ai-core` and set up the Python virtual environment:

```bash
cd services/ai-core

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Windows (Command Prompt):
.\venv\Scripts\activate.bat
# Linux / macOS:
source venv/bin/activate

# Install required dependencies
pip install -r requirements.txt
```

*(Optional Playwright install for browser automation):*
```bash
playwright install chromium
```

Return to the project root:
```bash
cd ../..
```

### Step 3: Set Up Desktop Frontend
Install the root and workspace npm dependencies:

```bash
# From project root:
npm install
npm --prefix apps/desktop install
```

---

## 💻 Running the App

### Option A: Run Everything from Project Root (Recommended)

1. **Start the Python AI Backend:**
   ```bash
   npm run backend:dev
   ```
   *The backend starts at `http://127.0.0.1:8000`.*

2. **In a second terminal, start the Desktop Application:**
   ```bash
   npm run tauri:dev
   ```
   *Compiles the Rust Tauri core, launches the desktop window, and connects to the backend.*

---

### Option B: Run Components Separately

#### 1. Backend Server:
```bash
cd services/ai-core
.\venv\Scripts\python.exe run.py
```

#### 2. Tauri Desktop Client:
```bash
cd apps/desktop
npm run tauri:dev
```

#### 3. Web Dev Mode Only (Browser preview without desktop wrapper):
```bash
cd apps/desktop
npm run dev
```

---

## ⚙️ Configuration & API Keys

Open Nexus OS, navigate to **Settings** in the left sidebar, and configure your preferred providers:

### 1. Claude (Anthropic)
* **API Key Mode:** Enter your `sk-ant-...` key in Settings.
* **Subscription CLI Mode (Zero API Token Cost):** If you have Claude Pro/Team, install the official `claude` CLI and authenticate once in terminal (`claude login`). Nexus will automatically use your local CLI session without charging API tokens!

### 2. OpenAI (ChatGPT)
* Enter your `sk-...` API key in Settings.

### 3. Google Gemini & Artbloom
* Enter your respective API keys in the Settings view.

### 4. Nullpk & Teacher Selection
* Set **Active Model** to `Nullpk (Local)`.
* Set **Default Teacher** to `Claude 3.5 Sonnet` or `ChatGPT GPT-4o`.
* Whenever Nullpk is asked a complex question it hasn't learned yet, it will autonomously escalate to your selected Teacher, solve the problem, and save the result to The Forge!

---

## 🔬 The Forge & Nullpk Engine

### How Learning Works
1. **Real-time Trajectory Capture:** Every time you use Training Mode or Nullpk consults a Teacher, the full reasoning trace and code are written to:
   ```
   services/ai-core/training_data/distillation_pairs.jsonl
   ```
2. **The Forge Telemetry:** Navigate to **The Forge** in the left navigation to monitor:
   * Total synthetic distillation examples collected.
   * Model convergence loss.
   * Intelligence autonomy score.
   * Recent distillation timeline.
3. **Weight Fine-Tuning (Periodic):**
   * Feed `distillation_pairs.jsonl` into a standard QLoRA fine-tuning script (using Unsloth).
   * Runs in **20–30 minutes** on any budget NVIDIA GPU (RTX 3050/3060) or on **Google Colab (Free T4)**.
   * Run `model.merge_and_unload()` to export your updated `nullpk-v1.gguf` binary.

---

## 🔗 Connecting Antigravity, Claude Desktop, or ChatGPT to Teach Nullpk

You can have **Claude**, **ChatGPT (OpenAI)**, **Gemini**, or **Antigravity** create things in your software (such as Rhino, Blender, FreeCAD, or your workspace) while **Nullpk** captures the workflow and learns from it in two ways:

### Option 1: Built-In Teacher + MCP (Inside Nexus)
1. **Connect your target software via MCP** in Nexus (e.g., `services/ai-core/mcp_servers.json`).
2. **Configure a Cloud Provider** in **Settings** (`claude`, `openai`, or `gemini` API key, or authenticated `claude` CLI):
   * **OpenAI**: `gpt-4o`, `gpt-4.1`, `gpt-4.1-mini`, `gpt-4o-mini`, `o3-mini`, `o1`
   * **Google Gemini**: `gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-2.0-flash`
   * **Claude**: `claude-sonnet-4-20250514`, `claude-3-7-sonnet-20250219`, `claude-3-5-sonnet-20241022`, `claude-3-5-haiku-20241022`
3. **Run the task** with your chosen cloud model or with **Nullpk + Teacher Model** enabled in Chat.
4. Verified trajectories are recorded in **The Forge**, where you can **Compile a Skill** (`POST /forge/skills/compile`) for immediate reuse or **Curate & LoRA-train** Nullpk (`POST /forge/train/submit`).

### Option 2: External Agent via Nexus Forge MCP Server (Antigravity / Claude Desktop / Cursor)
Nexus exposes a standalone stdio MCP server (`services/ai-core/nexus_ai/mcp/server.py`) so external AI apps using your subscription can send completed workflows straight into Nullpk's learning pipeline.

Add this to your MCP client config (e.g., `%APPDATA%\Claude\claude_desktop_config.json` or Antigravity's MCP settings):

```json
{
  "mcpServers": {
    "nexus-forge": {
      "command": "C:\\Users\\naqas\\Desktop\\Programming\\Nexus\\services\\ai-core\\venv\\Scripts\\python.exe",
      "args": ["-m", "nexus_ai.mcp.server"],
      "cwd": "C:\\Users\\naqas\\Desktop\\Programming\\Nexus\\services\\ai-core"
    }
  }
}
```

#### Available MCP Tools
* `nexus_record_trajectory` — Records an external AI's completed `objective` and `steps` into The Forge (set `compile_skill: true` to immediately compile a reusable Skill for Nullpk).
* `nexus_compile_skill` — Compiles a recorded `trajectory_id` into a parameterized Skill (`services/ai-core/skills/*.json`).
* `nexus_list_skills` — Lists all Skills currently available to Nullpk.
* `nexus_list_trajectories` — Lists recent trajectories recorded in The Forge.

#### HTTP Trajectory Importer
You can also import external trajectories directly over HTTP via `POST /forge/trajectories/import` (or `api.importForgeTrajectory(...)` in the desktop client).

---

## 📂 Project Structure

```
Nexus/
├── apps/
│   └── desktop/                  # Tauri v2 + React 19 Desktop Application
│       ├── src/                  # React components & UI views (Chat, Forge, Settings)
│       ├── src-tauri/            # Rust native backend (Screen vision, AI IPC, window management)
│       └── package.json
├── services/
│   └── ai-core/                  # Python FastAPI Core
│       ├── nexus_ai/
│       │   ├── agent/            # Intelligence Router, Memory Manager, Task Planner
│       │   ├── automation/       # Headless Browser & Computer Shell automation
│       │   ├── forge/            # Distillation logger & telemetry engine
│       │   ├── mcp/              # Universal MCP Host & Client manager
│       │   ├── providers/        # LLM Providers (Claude, OpenAI, Gemini, Ollama, Nullpk)
│       │   └── rag/              # ChromaDB vector store & chunking engine
│       ├── run.py                # Server entrypoint
│       └── requirements.txt
├── docs/                         # Architecture blueprints & specs
│   └── NULLPK_INTELLIGENCE_ARCHITECTURE.md
├── package.json                  # Root npm workspace configuration
└── README.md
```

---

## 🧪 Verification & Testing

Run the full verification suite from the project root:

```powershell
# 1. Python AI Core test suite (339 tests: agent runtime, Forge, RAG, MCP, CAD, voice, security)
.\services\ai-core\venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider

# 2. Targeted CAD, Vision, Teacher-Safety & Voice tests
.\services\ai-core\venv\Scripts\python.exe -m pytest tests/test_vision_cad.py tests/test_voice_memory.py -v -p no:cacheprovider

# 3. Desktop Frontend TypeScript check
cd apps\desktop; npx tsc --noEmit -p .

# 4. Tauri Rust backend check
cd apps\desktop\src-tauri; cargo check
```

See [docs/RELEASE_VERIFICATION.md](docs/RELEASE_VERIFICATION.md), [docs/CAD_AUTOMATION.md](docs/CAD_AUTOMATION.md), and [docs/VOICE.md](docs/VOICE.md) for detailed test evidence and architecture notes.

---

## ❓ Troubleshooting

### 1. `Port 8000 already in use`
If the Python backend process remained running in the background:
```powershell
netstat -ano | findstr :8000
taskkill /F /PID <PID_NUMBER>
```

### 2. `Missing script: "tauri:dev"`
Ensure you either:
* Run from root using `npm run tauri:dev` (configured in root `package.json`), OR
* Run inside `apps/desktop`: `cd apps/desktop && npm run tauri:dev`.

### 3. Rust Compiler or Cargo Errors
Ensure you have the latest Rust toolchain installed:
```bash
rustup update stable
```

---

## 📄 License

This project is licensed under the **Apache License 2.0**. See the [LICENSE](LICENSE) file for details.
