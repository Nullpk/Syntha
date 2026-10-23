# Nexus V7.1.2 — Test Evidence & Live Integration Validation

## 1. Automated Test Suite Execution

### Backend Python Suite
- **Command:** pytest tests/test_opencode_engine.py tests/test_opencode_provider.py tests/test_opencode_coding_mission.py
- **Result:** 11 passed in 24.80s (100% pass rate).
- **Coverage:**
  - 	est_opencode_engine.py: Engine client health, session creation, prompt execution, AST diff parsing, abort handling, timeout fallback.
  - 	est_opencode_provider.py: OpenCode provider abstraction, model listing, chat execution, error propagation.
  - 	est_opencode_coding_mission.py: Full end-to-end coding mission lifecycle, AST verification, diff inspection, step completion.

### Desktop Frontend Build Verification
- **Command:** 
pm run build
- **Output:**
  - Vite build completed in 5.15s.
  - Chunks generated: index.html, ssets/index-*.js, ssets/index-*.css.
  - Zero TypeScript or bundling errors.

### Rust Tauri Desktop Core
- **Command:** cargo check
- **Output:**
  - Finished dev [unoptimized + debuginfo] target(s) in 4.29s.
  - Zero compile errors.

---

## 2. Live OpenCode + Nullpk Integration Instructions

To perform live integration testing with a physical OpenCode daemon:

1. **Start Nullpk Backend with Loopback Bridge:**
   `ash
   cd services/ai-core
   python -m uvicorn nexus_ai.main:app --host 127.0.0.1 --port 8000
   `

2. **Launch Local OpenCode Daemon:**
   `ash
   opencode serve --port 4096
   `

3. **Execute Live Integration Test:**
   `ash
   pytest tests/test_opencode_live_integration.py -v -s
   `
   *Note: If the daemon is not running on port 4096, the live test suite safely skips with @pytest.mark.skipif, preventing false failures in isolated CI environments.*
