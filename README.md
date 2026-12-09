# 🌌 Nexus AI OS — Self-Learning Local AI Agent & Autonomous Desktop Operating System

<div align="center">

**An open-source, offline-first autonomous AI desktop agent with local GGUF LLM inference (`llama.cpp`), automated teacher-student distillation (QLoRA / Skills), headless 3D CAD automation (Blender, FreeCAD, Rhino, Fusion 360), Playwright browser control, offline Whisper voice, and a Universal Model Context Protocol (MCP) Hub.**

[![Tauri v2](https://img.shields.io/badge/Tauri-v2.0-24C8D8?style=for-the-badge&logo=tauri&logoColor=white)](https://tauri.app/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Rust](https://img.shields.io/badge/Rust-2021-DEA584?style=for-the-badge&logo=rust&logoColor=black)](https://www.rust-lang.org/)
[![Tests](https://img.shields.io/badge/Tests-339%20Passing-22C55E?style=for-the-badge)](#verification--testing)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue?style=for-the-badge)](LICENSE)

[Why Nexus?](#-why-nexus) • [Key Features](#-detailed-features) • [Architecture](#-architecture) • [Quick Start](#-quick-start) • [The Forge & Distillation](#-the-forge--nullpk-self-learning-engine) • [MCP Integration](#-universal-mcp-hub--external-agent-teaching) • [Verification & Testing](#-verification--testing)

</div>

---

## 📖 What Is Nexus AI OS?

**Nexus AI OS** is a local-first **Personal AI Operating System** built with **Tauri v2 (Rust)**, **React 19**, and a high-performance **Python FastAPI AI Core**. Unlike chat-only LLM wrappers, Nexus actually executes multi-step engineering, coding, CAD, and browser workflows directly on your desktop—and **learns from every solved task** so you stop paying cloud API fees for repeated work.

At its core is **Nullpk**, an ultra-lightweight local foundation model (1.5B–3B parameters, 4-bit GGUF running in ~1.5–2.2 GB RAM on consumer GPUs or CPU-only machines). Whenever Nullpk hits a complex task beyond its local weights, it optionally escalates to a frontier **Teacher Model** (**Claude**, **OpenAI GPT-4o / o3-mini**, or **Google Gemini**), verifies the outcome, records the trajectory in **The Forge**, stores it in instant episodic vector memory (**ChromaDB**), and compiles reusable **Skills** or QLoRA adapters—so the next time, it runs locally, privately, and **100% offline**.

---

## ⚡ Why Nexus?

| Pain Point | Typical Cloud AI Chatbots | **Nexus AI OS** |
| :--- | :--- | :--- |
| **Recurring API Costs** | You pay cloud tokens every time you repeat a workflow | **Teacher-Student Distillation** captures solutions into Skills, instant RAG memory, and QLoRA weights for free local replay |
| **Chat-Only Output** | Gives you snippets to copy-paste manually | **Autonomous Execution** drives Blender/CAD, Playwright browser, shell commands, filesystem, and coding agents |
| **Unverified Hallucinations** | Claims "Done!" even when code or files are broken | **Outcome Verifier & Self-Repair** checks file contracts, STL manifoldness, and test suites before marking a task complete |
| **Tool Fragmentation** | Re-configure tools separately in every AI app | **Universal MCP Host + Forge MCP Server** — connect a tool once for all models, and let Claude Desktop / Cursor teach Nullpk |
| **Offline & Privacy** | Stops working without internet; sends audio/screen to cloud | **Offline-First** local GGUF LLM, local `faster-whisper` STT, local ChromaDB/SQLite memory, and 1-click vision privacy toggle |
| **Heavy Hardware Needs** | Requires 24 GB+ VRAM for local models | **Consumer Hardware Ready** — runs 1.5B–3B 4-bit GGUF on 4–8 GB RAM (CPU or budget GPU like RTX 3050/4060) |

---

## ✨ Detailed Features

### 🧠 1. Nullpk Local Foundation Model & Self-Learning Engine ("The Forge")
- **Native `llama.cpp` GPU & CPU Inference:** Runs 4-bit quantized GGUF models (`nullpk-1.5b.gguf`, `nullpk-3b.gguf`) with automatic CUDA offload (`n_gpu_layers=-1`), safe CPU fallback, context-window budgeting, and serialized inference queueing.
- **Autonomous Teacher-Student Escalation:** When Training Mode is enabled and Nullpk emits `<CONSULT_TEACHER>` (or you prefix `@teacher`), Nexus consults your configured cloud teacher (**Claude**, **OpenAI**, or **Gemini**) under explicit privacy/consent policies (`LOCAL_ONLY`, `ASK_BEFORE_ESCALATION`, `APPROVED_AUTO_ESCALATION`, `MANUAL_TEACHER`).
- **Error-Safe Distillation:** Failed or rate-limited teacher responses (`model == "error"` or empty output) are strictly rejected and never poison The Forge or vector memory—Nexus falls back cleanly to Nullpk's local response.
- **Instant Episodic Memory (ChromaDB RAG):** Verified teacher solutions are immediately stripped of routing tags and indexed into local ChromaDB so paraphrased follow-up questions recall the answer on the very next turn with zero retraining delay.
- **Skill Compiler & Packages:** Convert any verified trajectory into a parameterized, reusable JSON Skill (`POST /forge/skills/compile`) with enable/disable toggles and package import/export.
- **QLoRA Fine-Tuning & Atomic Promotion Gate:** Curate versioned dataset snapshots (`train`/`eval`/`test`), run LoRA/QLoRA fine-tuning, convert adapters to GGUF (`lora_converter.py`), evaluate across a **16-domain behavioral benchmark**, and atomically promote or roll back adapters only when accuracy gates pass.

### 🎯 2. Autonomous Mission Control, Verification & Coding Engine
- **Checkpointed Multi-Step Agent Runtime:** Plans, executes, pauses, resumes, and cancels long-running autonomous missions with SQLite checkpoint persistence (`nexus_ai_tasks.db`) and crash recovery.
- **Outcome Verifier & Self-Repair Loop:** Validates every step and final deliverable against declared verification rules and caller-owned file outcome contracts (`file_exists`, `file_content_equals`, command exit codes, test runs). On failure, triggers bounded inline self-repair and checkpointed goal replanning without requiring manual "try again" prompts.
- **OpenCode Coding Agent Integration:** Dedicated adapter (`opencode_adapter.py`) and Mission Control UI for autonomous software engineering tasks with session reconciliation and cancellation support.
- **Human-in-the-Loop Security & Approvals:** Permission tiers (`READ_ONLY`, `LOW_RISK_WRITE`, `SENSITIVE`, `HIGH_RISK`), workspace path isolation, AST/sandbox checks, Windows Job Object limits, and interactive approval cards for sensitive shell or filesystem actions.

### 🛠️ 3. Headless 3D CAD & 3D Printing Automation Pipeline
- **Headless Blender Automation (`cad_blender_script`):** Auto-discovers Blender (`NEXUS_BLENDER_PATH`, `PATH`, or standard Windows/macOS/Linux install paths), executes `bpy` Python scripts headlessly (`blender -b --factory-startup -noaudio --python-exit-code 1 -P <script>`), verifies expected `.stl`/`.obj` outputs, and returns automated mesh diagnostics.
- **Automated Visual Preview Rendering (`cad_blender_render_preview`):** Imports `.stl` or `.obj` meshes into headless Blender, auto-frames camera and lighting around the bounding box, and renders an 800×600 PNG preview via Workbench for visual inspection prior to 3D printing.
- **Binary & ASCII STL Mesh Inspector (`cad_inspect_stl`):** Computes exact bounding-box dimensions ($X, Y, Z$ in mm), triangle counts, and 2-manifold edge watertightness checks to catch non-manifold geometry before slicing.
- **Multi-CAD Ecosystem Support:** Includes headless **FreeCAD** batch scripting (`cad_freecad_script`), an **Autodesk Fusion 360** local bridge (`cad_fusion360_bridge`), and **Rhino 3D** MCP integration.

### 🌐 4. Native Browser Automation & Live Web Research
- **Integrated Playwright Browser Engine:** Dedicated in-app **Nexus Browser** view with multi-tab management, live viewport screenshots, DOM observation, interactive takeover modes, and an activity timeline.
- **Autonomous Web Research:** Navigates websites, fills forms, extracts structured data, and supports web search tools with domain/security guardrails.

### 🔌 5. Universal MCP Host & External Agent Teaching
- **Central Model Context Protocol (MCP) Host:** Connect any stdio MCP server once in Nexus (`mcp_servers.json` or the **MCP** UI tab) and expose its tools to every configured model (Nullpk, Claude, OpenAI, Gemini, Ollama) with automatic tool discovery (`discover_tools`).
- **Reverse Teaching via Nexus Forge MCP Server:** Run `python -m nexus_ai.mcp.server` so external AI clients (**Claude Desktop**, **Cursor**, **Antigravity**) can stream their completed workflows directly into Nullpk's Forge and Skill Registry.

### 🎙️ 6. Offline Omni Voice Mode & Native Rust Vision
- **Offline-First Local Whisper STT (`POST /voice/transcribe`):** Defaults to local **`faster-whisper`** (with cached models and non-blocking `asyncio.to_thread`), cascading to `openai-whisper` or `SpeechRecognition`, and optionally supporting cloud OpenAI `whisper-1` with automatic local fallback. Preserves `.webm`, `.wav`, `.mp3`, and `.m4a` inputs.
- **Local TTS & Voice Activity Detection (VAD):** Native Windows SAPI / cross-platform `pyttsx3` text-to-speech plus real-time RMS energy VAD on 16-bit PCM streams.
- **Native Rust Screen Capture (`vision.rs`):** Built into the Tauri v2 backend with a 1-click privacy toggle in the top bar and authenticated loopback delivery (`X-Nexus-Token`) to the multimodal VLM context engine.

### 🧩 7. Multi-Tier Memory, Security & OpenAI-Compatible Bridge
- **4-Scope Structured Memory + Knowledge Graph:** Working, Episodic, Semantic, and Procedural SQLite memory (`nexus_memory.db`) with full CRUD UI, export, and entity-relationship graph extraction.
- **Loopback Security & Encrypted Credentials:** Constant-time session token authentication (`X-Nexus-Token`), Host/Origin DNS-rebinding protection, masked credential hints (never exposes plaintext API keys to the frontend), and E2EE sync utilities.
- **OpenAI-Compatible Local API (`/v1/models`, `/v1/chat/completions`):** Point third-party tools and editors directly at Nexus's local server.

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                 Nexus Desktop Frontend (Tauri v2 + React 19 + TS)            │
│  Chat • Mission Control • The Forge • Nexus Browser • MCP • Memory • Vision  │
└───────────────────────────────────────┬──────────────────────────────────────┘
                                        │ Authenticated Loopback (X-Nexus-Token)
┌───────────────────────────────────────▼──────────────────────────────────────┐
│                      Nexus AI Core (Python FastAPI)                          │
│                          http://127.0.0.1:8000                               │
├──────────────────┬──────────────────┬──────────────────┬─────────────────────┤
│  Agent Runtime   │    The Forge     │   Tool & MCP     │  Memory, Voice &    │
│  & Router        │  (Self-Learning) │   Dispatcher     │  Vision             │
│ • Intent Routing │ • Trajectories   │ • Blender/CAD    │ • ChromaDB RAG      │
│ • Task Planner   │ • Skill Compiler │ • Playwright     │ • 4-Scope Memory DB │
│ • Verifier &     │ • Dataset Curate │ • Shell/Files    │ • Local Whisper STT │
│   Self-Repair    │ • QLoRA Trainer  │ • OpenCode Eng.  │ • Rust Screen Cap   │
│ • Teacher Hook   │ • Eval Gate      │ • MCP Host/Srv   │ • Security Sandbox  │
└────────┬─────────┴──────────────────┴──────────────────┴─────────────────────┘
         │
         ├────────────────────────────────────────────────┐
         ▼                                                ▼
┌──────────────────────────────┐        ┌──────────────────────────────────────┐
│   Local Student Engine       │        │      Optional Teacher Models         │
│   Nullpk (1.5B – 3B GGUF)    │◄────── │ • Claude (API or local CLI)          │
│   llama.cpp (CUDA / CPU)     │Distill │ • OpenAI (GPT-4o / GPT-4.1 / o3-mini)│
│   Runs 100% Offline          │        │ • Google Gemini (2.5 Flash / Pro)    │
└──────────────────────────────┘        │ • Ollama (Local)                     │
                                        └──────────────────────────────────────┘
```

---

## 📋 Prerequisites

| Dependency | Minimum Version | Purpose |
| :--- | :--- | :--- |
| **Node.js & npm** | Node `v18+` (`v20+` recommended) | React 19 + Vite desktop frontend |
| **Python** | `3.10+` / `3.11+` | FastAPI AI Core, `llama-cpp-python`, ChromaDB, Forge |
| **Rust & Cargo** | `1.75+` | Tauri v2 native desktop shell & screen vision |
| **C++ Build Tools** | Visual Studio Build Tools (Windows) | Native compilation for Rust/Tauri and `llama-cpp-python` |
| **Blender** *(Optional)* | `3.6+` / `4.x` / `5.x` | Headless 3D CAD script execution & PNG preview rendering |
| **FreeCAD / Rhino / Fusion 360** *(Optional)* | Latest | Extended parametric CAD automation |
| **Claude CLI** *(Optional)* | Latest | Subscription-based Claude execution with zero API token cost |

---

## 🚀 Quick Start

### 1. Clone the Repository
```bash
git clone https://github.com/<your-username>/<your-repo-name>.git
cd <your-repo-name>
```

### 2. Set Up the Python AI Core Backend
```powershell
cd services/ai-core
python -m venv venv

# Activate virtual environment
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# macOS / Linux:
# source venv/bin/activate

pip install -r requirements.txt

# Optional: Install Playwright Chromium for browser automation
playwright install chromium

cd ../..
```

### 3. Install Desktop Frontend Dependencies
```bash
npm install
npm --prefix apps/desktop install
```

### 4. Download Local Nullpk Models *(Optional if bringing your own GGUF)*
```bash
npm run setup:models
```
Place GGUF models (`nullpk-1.5b.gguf` / `nullpk-3b.gguf`) inside `services/ai-core/models/`.

### 5. Run Nexus AI OS
**Terminal 1 — Start the Python AI Core (`http://127.0.0.1:8000`):**
```bash
npm run backend:dev
```

**Terminal 2 — Launch the Tauri v2 Desktop App:**
```bash
npm run tauri:dev
```

*(Prefer browser-only preview without the Rust desktop shell? Run `npm run dev` instead.)*

---

## ⚙️ Configuration & Providers

Open **Settings** in the sidebar to configure optional cloud teachers (all credentials are stored securely and returned to the UI only as masked hints):

- **Nullpk (Local Default):** Works immediately offline with zero API keys.
- **Claude (Anthropic):** Enter an `sk-ant-...` API key, **or** install and authenticate the official `claude` CLI (`claude login`) to use your existing Claude subscription with zero API token charges.
- **OpenAI (ChatGPT):** Enter an `sk-...` API key (`gpt-4o`, `gpt-4.1`, `gpt-4.1-mini`, `o3-mini`).
- **Google Gemini:** Enter a Gemini API key (`gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-2.0-flash`).
- **Ollama:** Automatically detects local Ollama instances.

To enable self-learning in Chat, select **Nullpk (Local)** as your active model, choose your **Default Teacher**, and toggle **Training Mode** (or prefix any prompt with `@teacher`).

---

## 🔬 The Forge & Nullpk Self-Learning Engine

1. **Trajectory Capture:** Verified autonomous runs and successful teacher consultations are recorded in SQLite (`nexus_ai_trajectories.db`) with provenance, verification evidence, and consent metadata.
2. **Skill Compilation:** Compile any verified trajectory into a reusable Skill (`POST /forge/skills/compile`) that Nullpk immediately applies to future matching tasks.
3. **Dataset Curation & QLoRA Fine-Tuning:** Curate deduplicated `train`/`eval`/`test` snapshots (`POST /forge/dataset/curate`), run QLoRA training (`npm run forge:train` or `POST /forge/train/submit`), convert LoRA weights to GGUF, and gate promotion on the 16-domain benchmark (`POST /forge/evaluate` → `POST /forge/promote`).

---

## 🔗 Universal MCP Hub & External Agent Teaching

Nexus exposes a standalone stdio MCP server (`services/ai-core/nexus_ai/mcp/server.py`) so external AI tools (**Claude Desktop**, **Cursor**, **Antigravity**) can send completed workflows directly into Nullpk's learning pipeline.

Add to your MCP client configuration (replace `<path-to-repo>` with your local checkout path):

```json
{
  "mcpServers": {
    "nexus-forge": {
      "command": "<path-to-repo>/services/ai-core/venv/Scripts/python.exe",
      "args": ["-m", "nexus_ai.mcp.server"],
      "cwd": "<path-to-repo>/services/ai-core"
    }
  }
}
```

**Exposed Forge MCP Tools:**
- `nexus_record_trajectory` — Records an external agent's completed `objective` and `steps` into The Forge (optional `compile_skill: true`).
- `nexus_compile_skill` — Compiles a recorded `trajectory_id` into a parameterized Skill (`services/ai-core/skills/*.json`).
- `nexus_list_skills` — Lists all Skills available to Nullpk.
- `nexus_list_trajectories` — Lists recent trajectories recorded in The Forge.

You can also import trajectories over HTTP via `POST /forge/trajectories/import`.

---

## 📂 Project Structure

```text
Nexus/
├── apps/
│   └── desktop/                  # Tauri v2 + React 19 + TypeScript Desktop App
│       ├── src/                  # Chat, Mission Control, Forge, Browser, MCP, Memory, Settings
│       └── src-tauri/            # Rust native core (screen vision, SQLite, auth IPC)
├── services/
│   └── ai-core/                  # Python FastAPI AI Core
│       ├── nexus_ai/
│       │   ├── agent/            # Router, Runtime, Planner, Executor, Verifier, OpenCode Adapter
│       │   ├── automation/       # Desktop & shell control with Windows app auto-discovery
│       │   ├── browser/          # Playwright browser engine, DOM observer, screenshot service
│       │   ├── forge/            # Trajectories, Skill Compiler, Dataset Curator, QLoRA Trainer, Eval Gate
│       │   ├── intelligence/     # Model router, capability registry, cost tracker, diagnostics
│       │   ├── mcp/              # Universal MCP Host + Nexus Forge stdio MCP Server
│       │   ├── providers/        # Nullpk (llama.cpp), Claude, OpenAI, Gemini, Ollama, OpenAI Bridge
│       │   ├── rag/              # ChromaDB vector store & document chunker
│       │   ├── security/         # Token auth, permissions, sandbox, audit log, credentials
│       │   ├── tools/            # Builtin tools (Blender/FreeCAD/Fusion/STL CAD, Files, System, Web)
│       │   ├── vision/           # Multimodal VLM screen context engine
│       │   └── voice/            # Offline faster-whisper STT, SAPI/pyttsx3 TTS, RMS VAD
│       └── run.py                # Backend entrypoint
├── docs/                         # Architecture specs, CAD, Voice, MCP, Security & Verification reports
├── tests/                        # 339 automated backend, CAD, voice, security & agent tests
└── package.json                  # Root workspace scripts
```

---

## 🧪 Verification & Testing

Run the full verification suite from the project root:

```powershell
# 1. Full Python AI Core test suite (339 passing tests)
.\services\ai-core\venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider

# 2. Targeted CAD (headless Blender + STL), Vision, Teacher-Safety & Offline Voice tests
.\services\ai-core\venv\Scripts\python.exe -m pytest tests/test_vision_cad.py tests/test_voice_memory.py -v -p no:cacheprovider

# 3. Desktop Frontend TypeScript check
cd apps\desktop; npx tsc --noEmit -p .

# 4. Tauri Rust backend check
cd apps\desktop\src-tauri; cargo check
```

See [docs/RELEASE_VERIFICATION.md](docs/RELEASE_VERIFICATION.md), [docs/CAD_AUTOMATION.md](docs/CAD_AUTOMATION.md), and [docs/VOICE.md](docs/VOICE.md) for full test evidence and architecture details.

---

## ❓ Troubleshooting

- **Port `8000` already in use:**
  ```powershell
  netstat -ano | findstr :8000
  taskkill /F /PID <PID_NUMBER>
  ```
- **Blender not detected automatically:** Set `NEXUS_BLENDER_PATH` to your `blender.exe` / `blender` binary, or add Blender to your system `PATH`.
- **Rust / Tauri build errors:** Run `rustup update stable` and ensure Visual Studio C++ Build Tools are installed on Windows.

---

## 🤝 Contributing & License

Contributions, bug reports, MCP server templates, and new CAD/agent skills are welcome! Please open an issue or pull request.

Licensed under the **Apache License 2.0** — see [LICENSE](LICENSE) for details.
