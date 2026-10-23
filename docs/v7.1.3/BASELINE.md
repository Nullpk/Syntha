# Nexus V7.1.3 — Baseline Audit Report

## 1. Environment & Repository Status
- **Repository HEAD:** `b592fb55e24001dc1590dc6ae980733f0b7c8965` (master)
- **Branch:** `master` (clean working tree)
- **Host OS:** Windows 11 (build 26100)
- **Hardware Profile:** NVIDIA RTX A2000 Laptop GPU (4095 MiB VRAM, Compute Capability 8.6, CUDA 12.4 offload active)
- **Python Runtime:** Python 3.11.9 (`services/ai-core/venv`)
- **OpenCode Installed:** Version `1.19.4` (`C:\Users\naqas\AppData\Roaming\npm\opencode.exe`)
- **Active Foundation Models Found in `services/ai-core/models`:**
  - `nullpk-3b.gguf` (1,929,903,168 bytes, Qwen2.5-3B-Instruct Q4_K_M)
  - `nullpk-1.5b.gguf` (986,048,576 bytes, Qwen2.5-Coder-1.5B-Instruct Q4_K_M)

---

## 2. Baseline Test Results & Critical Defects Discovered

### A. Nullpk Error Propagation Defect
- **Observation:** In `services/ai-core/nexus_ai/providers/nullpk_provider.py` (lines 313-335), when a model file is missing or GPU execution fails, the provider catches the exception and returns a valid `ChatResponse` containing:
  ```python
  ChatResponse(content="⚠️ [Nullpk Native Engine Notice]: ...", model="nullpk-local-notice")
  ```
- **Impact:** Callers (such as agent planners, mission orchestrators, or external OpenCode clients) interpret infrastructure/model loading crashes as valid model text completions rather than failures, leading to corrupted agent trajectories and silent failures.

### B. Incomplete OpenAI Loopback Bridge Defect
- **Observation:** In `services/ai-core/nexus_ai/main.py`:
  - `POST /v1/chat/completions` only accepts `model`, `messages`, `temperature`, `max_tokens`.
  - It completely lacks `tools`, `tool_choice`, `response_format`, `stop`.
  - It forces `stream=False` even when `stream=True` is requested.
  - It hardcodes `finish_reason: "stop"` regardless of whether the model requested tool execution.
  - `GET /v1/models` returns static fallback models even if files are missing or unhealthy.
- **Impact:** OpenCode (which requires standard OpenAI function calling schemas with `finish_reason: "tool_calls"`, unique `tool_call_id`, and SSE streaming) cannot execute coding tools via this bridge.

### C. OpenCode Engine Client API Discrepancy
- **Observation:** `OpenCodeEngineClient.create_session` previously submitted:
  ```json
  {"location": {"directory": workspace_root}, "directory": workspace_root, "title": ...}
  ```
  OpenCode 1.19.4 enforces `additionalProperties: false` on `POST /api/session`, causing HTTP 400/500 errors.
  The verified OpenCode 1.19.4 REST specification uses:
  - `POST /session?directory={workspace}` with body `{"title": ...}`
  - `POST /session/{sessionID}/message` with body `{"parts": [{"type": "text", "text": ...}], "model": {"providerID": "nullpk", "modelID": "nullpk-3b"}}`
  - `GET /session/{sessionID}/diff`
  - `POST /session/{sessionID}/abort`
- **Impact:** Live integration tests failed (`test_live_opencode_session_lifecycle` failed).

### D. Mock-Based Coding Verification Defect
- **Observation:** `test_opencode_coding_mission.py` passed previously only because it used `MockAutonomousCodingProvider` that emitted hardcoded tool call strings.
- **Impact:** No actual Nullpk inference or OpenCode execution was being validated end-to-end.

---

## 3. Baseline Test Suite Summary
- **OpenCode Test Suite (`tests/test_opencode_*.py`):**
  - `test_opencode_engine.py`: 7/7 PASSED (unit tests with mocks)
  - `test_opencode_coding_mission.py`: 1/1 PASSED (mock provider)
  - `test_opencode_live_integration.py`: 1 PASSED (health check), 1 FAILED (session lifecycle), 1 FAILED (abort/crash in mock qwen model)
- **Nullpk Standalone Hardware Check:**
  - `nullpk-3b.gguf` loaded directly on NVIDIA RTX A2000 Laptop GPU.
  - Generates valid text and structured tool calls when prompted with schema.
