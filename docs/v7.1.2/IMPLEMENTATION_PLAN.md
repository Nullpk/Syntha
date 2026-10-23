# Nexus V7.1.2 — Master Implementation Plan

## Phase 0: Baseline & Working Tree Audit
- Review commit history and current working tree status.
- Confirm all 310+ existing tests execute cleanly.
- Verify desktop application builds and runs without TypeScript or Tauri compile errors.

## Phase 1: Nullpk Inference Unification
- Unify default providers in main.py (IntelligenceRouter, TaskPlanner, /chat, /agent/tasks/create).
- Add /v1/models and /v1/chat/completions loopback endpoints to main.py backed by NullpkProvider.
- Remove hardcoded fallbacks to openai or qwen2.5-coder.

## Phase 2: OpenCode Engine Nullpk Alignment
- Configure OpenCodeEngineClient and OpenCodeAdapter to mandate model_provider=nullpk and model_id=nullpk-3b.
- Separate gent_engine (opencode vs native) from model_provider and model_id.
- Ensure execution sessions track Nullpk attribution accurately.

## Phase 3: Execution Verification & Safety
- Update OutcomeVerifier in 
exus_ai/agent/verifier.py to inspect opencode_execute diffs.
- Enforce workspace path containment security check.
- Validate Python AST syntax on all edited Python files before declaring mission steps verified.

## Phase 4: Recovery, Restart, and Cancellation
- Maintain SQLite checkpoints for missions, OpenCode sessions, and pending approvals.
- Ensure restart recovery queries external OpenCode session status and aborts safely if orphaned.
- Validate graceful cancellation via /api/session/{id}/abort.

## Phase 5: Production Validation & Release Artifacts
- Run unit and contract test suites.
- Document live verification procedures and local daemon startup commands.
- Update PROJECT_TRACKER.md and generate final engineering sign-off.
