# Nullpk Intelligence & Autonomous Distillation Architecture
**Document Version:** 1.0.0  
**Project:** Nexus AI Operating System  
**Core Model:** Nullpk (Local Lightweight Foundation Model)  
**Status:** Architecture Blueprint & Implementation Specification

---

## 1. Executive Summary

This document defines the architectural strategy for **Nullpk**, Nexus AI's local foundation model, designed to achieve frontier-grade intelligence (reasoning, problem-solving, 3D CAD/coding, system automation) while maintaining an ultra-lightweight hardware footprint runnable on standard consumer hardware (4GB–8GB RAM, CPU-friendly, ~1.5GB–2.2GB VRAM/RAM).

The system pairs **Nullpk (Local Student)** with **Claude 3.5 Sonnet and ChatGPT / GPT-4o (Frontier Teachers)** via an autonomous fallback and distillation loop, universal Model Context Protocol (MCP) tooling, and headless tool execution (Blender, Rhino, Browser, Shell).

---

## 2. MCP, CLI & Model Interoperability

### 2.1 The Nature of Model Context Protocol (MCP)
* **Client / Host:** The LLM application orchestrator (e.g., Nexus AI Core, Claude Desktop, Claude Code CLI).
* **Server:** The tool and resource provider (e.g., Blender MCP, Filesystem MCP, Puppeteer Browser MCP).
* **Universal Standard:** MCP is model-agnostic. Installing an MCP server once inside Nexus AI exposes those tools to **all connected models** (Nullpk, Claude, ChatGPT, Gemini).

```
                        ┌────────────────────────┐
                        │   MCP Server Registry  │
                        │ (Blender, Rhino, Web)  │
                        └───────────┬────────────┘
                                    │ (stdio / JSON-RPC)
                        ┌───────────▼────────────┐
                        │   Nexus AI Core Host   │
                        │     (MCPManager)       │
                        └───────────┬────────────┘
                                    │
         ┌──────────────────────────┼──────────────────────────┐
         ▼                          ▼                          ▼
   [Nullpk (Local)]         [Claude 3.5 Sonnet]         [ChatGPT (GPT-4o)]
  Can use all tools!        Can use all tools!         Can use all tools!
```

### 2.2 Using Subscriptions vs. Pay-Per-Token APIs
Instead of incurring direct per-token API charges, models can be accessed via:
1. **Local CLI Bridges (`claude-code` CLI / OpenAI CLI):** 
   - Authenticates against personal Claude Pro/Team or OpenAI accounts.
   - Run in the background via stdio (`claude -p "prompt"`).
2. **Reverse MCP Bridge:** Exposing Nexus OS tools to Claude Desktop via `claude_desktop_config.json`.
3. **OpenAI-Compatible Local Proxies:** Headless session/token bridges exposing `localhost:8080/v1/chat/completions`.

---

## 3. The Autonomous Teacher-Student Distillation Loop

When Nullpk encounters a task outside its current parameter knowledge or technical training (e.g., *"Generate a 3D printable aerodynamic rocket"*):

```
[User Request: "Make 3D Printable Rocket"]
                 │
                 ▼
      [Nullpk (Local Student)]
                 │
     ┌───────────┴───────────┐
     ▼                       ▼
[Understands & Solves]   [Uncertain / Low Confidence]
     │                       │
[Outputs Solution]       [Triggers <CONSULT_TEACHER>]
                             │
            ┌────────────────┴────────────────┐
            ▼                                 ▼
   [Teacher: Claude 3.5]             [Teacher: ChatGPT GPT-4o]
            │                                 │
            └────────────────┬────────────────┘
                             ▼
              [Teacher Solves & Executes]
                             │
            ┌────────────────┴────────────────┐
            ▼                                 ▼
   [Streams to User]                 [Logs to "The Forge"]
                                     (distillation_pairs.jsonl + RAG)
                                              │
                                              ▼
                                     [Next time: Nullpk answers
                                      locally without cloud!]
```

### 3.1 Escalation Triggers
1. **Autonomous Tag:** Nullpk emits `<CONSULT_TEACHER>objective</CONSULT_TEACHER>` when detecting missing domain scripts, complex math, or non-trivial CAD geometry.
2. **Manual 1-Click UI Button:** The user can click *"⚡ Escalate to Teacher"* directly within the chat message.

### 3.2 Distillation Ingestion
* The Teacher's full trajectory—including chain-of-thought, tool invocations, code scripts, and execution outputs—is recorded into `The Forge` dataset (`distillation_pairs.jsonl`).
* The solution is instantly vectorized into Nexus Vector Store RAG so Nullpk can recall it immediately.

---

## 4. Deep Tool Execution (Blender, Rhino 3D, Browser)

Nullpk and Teacher models do not attempt to guess or hallucinate 3D geometries or real-time web data; they execute automated tools:

### 4.1 Blender (Headless Python API — `bpy`)
* **Execution:** `blender --background --python script.py -- output/rocket.stl`
* **Workflow:**
  1. Teacher/Nullpk writes a parametric `bpy` script (mesh primitives, booleans, overhang verification < 45°).
  2. The script runs headless; Blender compiles and validates geometry.
  3. Outputs verified `.stl` or `.obj` ready for 3D printing.

### 4.2 Rhino 3D (RhinoCompute & RhinoCommon)
* **Execution:** Parametric NURBS calculation via local RhinoCompute REST service or Rhino COM Python scripts.
* **Output:** Precise engineering `.step`, `.iges`, or `.3dm` files.

### 4.3 Browser (Puppeteer / Playwright MCP)
* **Execution:** Headless browser automation for live technical datasheets, printer bed dimensions, and filament specifications.

---

## 5. The Blueprint for World-Class Intelligence on Minimal Hardware

### Core Principle: "Small Brain, Infinite Memory & Tools"
Large models (70B–405B) allocate up to 90% of their weights to memorizing static encyclopedic trivia. Nullpk achieves frontier capabilities at **1.5B–3B parameters** by offloading trivia to external memory and computation to tools.

| Component | Architecture | Hardware Impact |
| :--- | :--- | :--- |
| **Base Weights** | 1.5B – 3B (Qwen2.5-Coder / Llama-3.2) quantized to 4-bit GGUF | **~1.2 GB – 2.2 GB RAM / VRAM** (CPU-friendly) |
| **Reasoning Engine** | DeepSeek-style `<think>` Chain-of-Thought reasoning distillation | High logical depth without bloated parameter count |
| **Memory / Facts** | Decoupled Local Vector Store (SQLite / Chroma / LanceDB) | **0 parameter cost**; stored on disk |
| **Computation** | Tool-First Reflex: Python, Shell, Blender CLI, Browser MCP | Zero hallucination; verified real-world execution |
| **Feedback Loop** | Verifiable Rewards & Self-Correction (RLVR) in The Forge | Trajectories with error logs and teacher corrections |

---

## 6. Implementation Roadmap

1. **Phase 1: Dual Provider & Teacher Selector**
   - Integrate Claude (Anthropic / CLI) alongside OpenAI, Gemini, and Ollama.
   - Add a "Teacher Model" selector in Settings and Chat Header.
2. **Phase 2: Router Auto-Escalation**
   - Update `router.py` to catch `<CONSULT_TEACHER>` tags and forward queries to the designated Teacher.
   - Pipe teacher outputs directly to `The Forge` distillation logger.
3. **Phase 3: Universal MCP Tool Expansion**
   - Register Blender headless script runner and Browser MCP inside `MCPManager`.
4. **Phase 4: Local Nullpk Model Deployment**
   - Package a 1.5B/3B GGUF model via local llama.cpp / Ollama runner as the default local engine.
