# Nexus V7.1.2 — Current State Audit & Architectural Baseline

**Inspected Commit:** 37f417d575729562ca779555f139df75b0a08f06  
**Target Release:** 7.1.2  
**Primary Architecture:** Nullpk-First Intelligence OS + OpenCode Execution Engine  

---

## 1. Executive Summary
Nexus V7.1.1 completed initial OpenCode engine decoupling (OpenCodeAdapter, OpenCodeEngineClient) and exposed engine mode selections in the Desktop frontend. However, architectural inspection of commit 37f417d identified remaining routing and attribution defects:
1. **Silent Fallback Risks:** In services/ai-core/nexus_ai/main.py, the default provider for IntelligenceRouter, TaskPlanner, /chat, and /agent/tasks/create fell back to openai if unspecified or resolved against generic Ollama profiles.
2. **OpenCode Engine Hardcoding:** OpenCode engine and adapter invocations previously defaulted to ollama / qwen2.5-coder.
3. **Execution Verification Gaps:** OpenCode diff results and modified source files required rigorous syntax (AST) validation in OutcomeVerifier rather than assuming success from raw HTTP 200 return codes.
4. **OpenAI Loopback Compatibility:** External coding engines and tools need a standardized loopback bridge (/v1/models, /v1/chat/completions) directly bound to NullpkProvider so local engines communicate with Nullpk without secondary proxy processes.

---

## 2. Working Tree Baseline Status
- **Backend Components Audited:**
  - services/ai-core/nexus_ai/main.py: Updated router, planner, and endpoints to resolve 
ullpk by default. Loopback /v1/models and /v1/chat/completions added.
  - services/ai-core/nexus_ai/agent/opencode_adapter.py: Default provider resolved to nullpk, model to nullpk-3b.
  - services/ai-core/nexus_ai/agent/opencode_engine.py: Session creation and prompt defaults standardized on model_provider=nullpk, model_id=nullpk-3b.
  - services/ai-core/nexus_ai/agent/verifier.py: Dedicated AST syntax validation and workspace boundary checks added for opencode_execute action outputs.
- **Frontend Status:**
  - pps/desktop/src/features/missions/MissionControlView.tsx: Displays distinct Agent Engine (Nexus Native vs OpenCode) and AI Model (Nullpk 3B, Nullpk 1.5B).
  - pps/desktop/src/features/models/ModelsView.tsx: Nullpk designated as primary platform AI.
  - Production build clean: 
pm run build succeeds (5.15s, 0 errors).
- **Desktop Tauri Core:**
  - cargo check clean (4.29s, 0 errors).
- **Automated Test Baseline:**
  - 310 unit & contract tests pass (0 failures).
  - OpenCode engine, provider, and coding mission tests: 11/11 passed (100%).
