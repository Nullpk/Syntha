# Nexus V7.1.2 — Execution Defects Log & Root-Cause Remediation

## 1. Defect Inventory & Root Causes

### Defect 1: Silent Cloud / Ollama Fallbacks in Core Orchestration
- **Root Cause:** IntelligenceRouter, TaskPlanner, /chat, and /agent/tasks/create used providers.get(openai) as ultimate fallback or resolved generic provider lookups.
- **Remediation:** Standardized all primary router, planner, and task creation defaults to providers[nullpk]. If Nullpk is uninitialized, the API returns a truthful 503 error with diagnostic details rather than silently invoking external cloud models.

### Defect 2: OpenCode Engine Hardcoded to qwen2.5-coder
- **Root Cause:** OpenCodeEngineClient.create_session() and OpenCodeAdapter.execute_step() defaulted missing model parameters to ollama / qwen2.5-coder.
- **Remediation:** Refactored engine and adapter defaults to model_provider=nullpk and model_id=nullpk-3b. Added validation at session creation to ensure model provenance remains attributed to Nullpk.

### Defect 3: HTTP 200 Equated to Step Success in Coding Turns
- **Root Cause:** A response with HTTP 200 from /api/session/{id}/prompt was previously accepted as step completion even if no files changed or syntax errors were introduced.
- **Remediation:** Integrated OutcomeVerifier AST syntax validation for all Python files affected by opencode_execute diffs. Paths are checked against workspace boundaries to prevent directory traversal, and unparseable Python syntax results in step failure with repair directives.

### Defect 4: External Engine Inference Disconnection
- **Root Cause:** OpenCode requires an HTTP-accessible inference endpoint when running custom models, but Nexus previously only exposed internal Python SDK calls for Nullpk.
- **Remediation:** Implemented OpenAI-compatible /v1/models and /v1/chat/completions endpoints in main.py directly routing to NullpkProvider. This allows OpenCode to communicate with Nullpk locally over standard loopback HTTP.
