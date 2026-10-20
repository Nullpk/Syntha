# Phase 1 progress — Nullpk 3B

Later update: the basic concurrent execution acceptance now passes after recovery and verification repairs, and the live backend has loaded the changes. See `PHASE1_COMPLETION.md`; the earlier unsuccessful experiments below remain historical evidence.

## Implemented foundation

- New autonomous tasks and the benchmark harness default to `nullpk-3b`. Explicit 3B selection never silently falls back to the 1.5B file when the 3B artifact is missing.
- Each task owns a separate orchestrator, planner, executor, live task object, and pinned provider/model wrapper. Planner requests no longer rely on a mutable global provider or a generic default model.
- Provider identity is stored with the checkpoint and resolved on recovery. Changing the default provider affects new tasks, not already-created ones.
- The runtime tracks background jobs, coalesces duplicate starts, persists background failures, and limits active task jobs to four. Completed/cancelled tasks cannot execute again through duplicate run requests.
- Pause and cancellation reach the live task object and are checked inside the action loop and after model inference. Shutdown pauses jobs at action boundaries and drains them before stopping native inference.
- One process-wide native worker serializes model loading, context budgeting, generation, and streaming. Admission is bounded to nine active/queued native requests; excess requests receive an explicit queue-full error.
- Cancelling an async inference caller does not release the native resource until the underlying worker actually stops. Adapter reload requests take effect at the next worker boundary.
- The executor prompt clarifies file creation, literal supplied content, named JSON arguments, and when to request verification.

This isolates execution state and protects native inference. Shared browser/CAD sessions and shared-file ownership remain Phase 7 work.

## Verification

```powershell
.\services\ai-core\venv\Scripts\python.exe -m pytest tests/test_phase1_isolation.py tests/test_agent_runtime.py tests/test_v5_continuous_agent.py -q --disable-warnings --maxfail=3
.\services\ai-core\venv\Scripts\python.exe scripts/verify_phase1_local.py --output docs/baseline/phase1-concurrent-NEW-RUN-3b.json
.\services\ai-core\venv\Scripts\python.exe scripts/run_outcome_baseline.py --output docs/baseline/outcomes-NEW-RUN-3b.json --model nullpk-3b --timeout 90
```

- Latest targeted run after the prompt clarification: **20 passed** in 12.48 seconds. These include concurrent task/provider/model isolation with real file operations, duplicate starts, cancellation, pause/resume, restart recovery, shutdown, native-slot retention, streaming closure, and deferred reload.
- Wider run: **40 passed, 1 failed**. The failure is `test_process_message_search_on_nullpk_com` in `test_router_direct_actions.py`. It also failed against the original HEAD versions of the changed production modules in a disposable source copy, confirming that it predates this work.
- Subsequent conversational-routing repair resolves that direct-search failure: the latest routing suite passes 13 tests, and the real 3B semantic regression set passes 16/16 cases. See `SEMANTIC_ROUTING_FIX.md`. This does not close the separate multi-agent task-completion acceptance check.
- Python compilation and whitespace checks on the changed files passed.

## Actual 3B outcomes

`docs/baseline/outcomes-phase1-2026-10-20-3b.json` records the five bounded cases using the real task runtime and the actual 3B GGUF hash. One generated coding artifact passed all independent function tests; the other four outcome checks failed. Even the passing coding artifact's task was marked FAILED by the runtime after exhausting its action budget. Therefore this run demonstrates **one functionally correct artifact, not one cleanly completed agent task**. One exception record originally retained a stale pre-run task object; the report now marks that runtime status as not captured, and the harness reloads persisted state on future exception paths.

The 1.5B baseline and this 3B run use different models and execution paths. Do not attribute the score difference solely to the Phase 1 code changes.

Two real concurrent 3B task runs are saved in:

- `docs/baseline/phase1-concurrent-2026-10-20-3b.json`
- `docs/baseline/phase1-concurrent-2026-10-20-3b-v2.json`

Both runs tracked two jobs on the shared native queue. Neither passed the full acceptance check. In the second run the BETA workspace contained the correct literal artifact, but the runtime still failed that task; ALPHA did not produce its artifact. These smoke tests begin with one fixed step to reduce dependence on initial planning, while still permitting the agent's normal replanning behavior.

## Acceptance still open

Phase 1's core isolation and scheduling code is implemented and tested, but its real-model acceptance condition remains open: two local agents must produce correct outputs and finish with verified COMPLETED statuses. Do not label the whole phase complete yet.

The real runs expose the next execution repairs:

1. Validate tool argument shapes before constructing ToolInvocation and return a useful observation for correction, instead of terminating the task on a positional list.
2. Handle optional null parameters at the schema boundary.
3. Distinguish recovered failures from unresolved failures. A failed preliminary read currently remains in step history and can poison verification even after the correct file is created.
4. Carry relevant prior-step observations into the next action prompt and prevent unnecessary replanning for missing output files.
5. Make final verification check the objective's actual artifacts and contents, rather than relying on all historical tool calls having succeeded.

Preserve the failed runs as evidence. Re-run concurrent 3B acceptance after these repairs, then move to the actual teacher-call integration in Phase 2.

## Runtime activation

These changes were exercised in isolated Python processes and source copies. The already-running Nexus backend must restart to load the new code. The saved deployment manifest was not presented as proof of model activation; real test responses and model hashes identify the 3B artifact used.
