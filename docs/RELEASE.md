# Release Engineering & Distribution

## 1. Release Packaging
Nexus is distributed as a native desktop bundle containing:
1. **Frontend Assets:** Optimized Vite React bundle (`dist/`).
2. **Native Tauri Binary:** Rust executable with embedded SQLite migrations and OS security handlers.
3. **Bundled AI Core:** Python sidecar binary compiled via PyInstaller or launched within an isolated virtualenv runtime.

## 2. Release Verification Criteria
Prior to publishing any production tag:
1. Full test suite passes: `pytest tests/` (100% pass rate).
2. Rust compiles with zero warnings: `cargo check` and `cargo test`.
3. Frontend compiles cleanly: `pnpm build` with zero TypeScript or styling errors.
4. Security audit passes: `.nexus_session_secret` is present, loopback restrictions are enforced, and path validation blocks directory escape.

## 3. Database Migration Strategy
Database schemas are versioned via SQL migration scripts. Backward-compatible schema evolution ensures that user conversations, memories, and model configs persist safely across updates.
