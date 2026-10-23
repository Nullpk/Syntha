# Nexus V7.1.2 — Nullpk Subsystem Inference Map

## 1. Architectural Mandate
Nullpk (
ullpk-3b and 
ullpk-1.5b) is the foundational generative AI model across the entire Nexus AI OS.
All generation, planning, tool selection, coding reasoning, memory synthesis, and agent workflows execute through the local Nullpk GPU/CPU inference engine (NullpkProvider) with dynamic verified LoRA adapters.

---

## 2. Comprehensive Subsystem Inference Registry

| Subsystem | Invocation Path | Default Provider | Default Model | Fallback / Escalation Policy | Telemetry Attribution |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Normal Chat** | main.py -> /chat | 
ullpk | 
ullpk-3b | Truthful error if model missing; explicit user switch required | Logged in chat response metadata & trace |
| **Mission Planning** | 
exus_ai/agent/planner.py | 
ullpk | 
ullpk-3b | Step decomposition validated against schema | Logged with plan ID and step metrics |
| **Autonomous Agent** | 
exus_ai/agent/runtime.py | 
ullpk | 
ullpk-3b | Native tool execution with bounded recovery loop | Every action records model_id=nullpk-3b |
| **OpenCode Coding** | 
exus_ai/agent/opencode_adapter.py | 
ullpk | 
ullpk-3b | Session creation binds Nullpk model to OpenCode | OpenCode turns attribute 
ullpk in diff metadata |
| **Browser Agent** | 
exus_ai/automation/browser.py | 
ullpk | 
ullpk-3b | Playwright executes DOM actions planned by Nullpk | Trace logs Nullpk DOM observation prompt |
| **Desktop OS Agent** | 
exus_ai/automation/computer.py | 
ullpk | 
ullpk-3b | Native OS APIs invoked from Nullpk action decisions | OS event stream records Nullpk action origin |
| **MCP Tool Selection**| 
exus_ai/mcp/manager.py | 
ullpk | 
ullpk-3b | Schema inspection & JSON arguments emitted by Nullpk | Tool invocation ID links to Nullpk trace |
| **CAD Automation** | 
exus_ai/agent/runtime.py (CAD skills) | 
ullpk | 
ullpk-3b | Fusion 360 / Rhino MCP tools called from Nullpk | Geometry verification verifies Nullpk outputs |
| **Memory Summarization**| 
exus_ai/agent/memory.py | 
ullpk | 
ullpk-3b | Generative distillation by Nullpk; deterministic embeddings | Extracted facts tagged with Nullpk provenance |
| **Forge Distillation** | 
exus_ai/forge/distillation.py | 
ullpk (Student) | 
ullpk-3b | Teacher models supervise when authorized; Nullpk fine-tuned | Dataset lineage records student/teacher separation |

---

## 3. Inference Gateway & Loopback Bridge
- **Gateway Endpoint:** POST /v1/chat/completions & GET /v1/models
- **Runtime Offload:** CUDA 12.4 via embedded llama-cpp-python with automatic CPU fallback.
- **Dynamic Adapters:** Active fine-tuned LoRA adapters loaded on-the-fly from model_promoter.get_active_deployment() without process restart.
