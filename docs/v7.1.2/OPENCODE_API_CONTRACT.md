# Nexus V7.1.2 — OpenCode API Contract Specification

## 1. Engine Architecture & Boundary
OpenCode is an external open-source autonomous coding agent engine executing commands, AST diffs, and workspace file modifications.
Nexus controls orchestration, lifecycle checkpointing, capability verification, and post-execution outcome validation.

- **Engine REST Endpoint:** http://127.0.0.1:4096
- **Engine Process:** Standalone headless server (opencode serve --port 4096)
- **Nexus Engine Client:** 
exus_ai/agent/opencode_engine.py (OpenCodeEngineClient)
- **Nexus Mission Adapter:** 
exus_ai/agent/opencode_adapter.py (OpenCodeAdapter)

---

## 2. API Endpoint Contract

| Method | Path | Request Payload | Response Schema | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| GET | /global/health or /api/health | None | {status: healthy} | Engine daemon liveness probe |
| POST| /api/session | {workspace_dir: ..., model: {providerID: nullpk, modelID: nullpk-3b}} | {session_id: ..., status: active} | Initializes coding workspace session |
| POST| /api/session/{id}/prompt | {prompt: ..., model: {providerID: nullpk, modelID: nullpk-3b}} | {status: completed, reply: ..., diffs: [...]} | Submits autonomous coding turn |
| GET | /api/session/{id}/diff | None | {diffs: [...]} | Retrieves uncommitted workspace diffs |
| POST| /api/session/{id}/abort | None | {status: aborted} | Hard aborts running coding turn |
| GET | /api/session/{id}/event | SSE query params | Stream of engine lifecycle events | Real-time event subscription |

---

## 3. Disambiguation of Engine, Provider, and Model
To prevent circular routing or accidental fallback to third-party providers:
1. gent_engine: opencode (Execution agent engine)
2. model_provider: nullpk (Local foundation LLM provider)
3. model_id: nullpk-3b (Authoritative model checkpoint)
4. inference_backend: llama.cpp (CUDA 12.4)

OpenCode connects back to Nexus's loopback OpenAI bridge (http://127.0.0.1:8000/v1) using the Nullpk model identity.
