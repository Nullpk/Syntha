# Phase 1: basic concurrent execution acceptance

## Shipped and active — 20 October 2026

The running Python backend has been restarted with the routing and execution repairs. Backend health returns HTTP 200. No active agent or training jobs were present before either restart.

Live evidence:

- `docs/baseline/live-routing-verification-2026-10-20.json`: the real 3B model answered `whats your name` with `My name is Nullpk.`, no task ID and no tools.
- `docs/baseline/live-file-verification-2026-10-20-3b.json`: an ordinary language request to create a greeting file completed through the live Agent API. Task `task_4a924cd150ff` finished COMPLETED, and an independent read confirmed the exact requested content `Hello from Nexus`.
- `docs/baseline/phase1-concurrent-recovery-2026-10-20-3b.json`: two jobs were tracked concurrently using the real 3B model and shared inference queue. Each created the correct literal in its own workspace and finished COMPLETED. These smoke tasks begin with a fixed single step and explicit content constraints; they verify concurrent execution, not broad planning ability.

## Repairs

- Tool argument validation uses registered parameter types and defaults. Missing/null required values and positional lists become useful model observations instead of unhandled task exceptions. Optional null values use the declared default, including read_file.max_lines.
- Handler error payloads and unavailable states are failures rather than successful tool results.
- Later successful attempts can resolve earlier failures when the operation matches, or a missing-file read is followed by a successful read/write of the same real file. Recovery evidence is computed from history and the filesystem; a caller-supplied recovered flag is ignored. Original failed records remain in history.
- Prior tool observations survive step transitions and resume, reducing repeated rediscovery.
- Exact file-content checks are available as declared verification rules. Once a declared exact outcome is verified, the step can complete without waiting for the model to repeat a write or announce completion.
- Planner-supplied supported artifact checks are retained. Exact result constraints survive replanning and are rechecked at final verification.
- Invocation/result pairing uses invocation IDs rather than list positions.

These are general execution and verification rules. No phrase-specific assistant answer or special handler for a name question was added.

## Test results

Latest focused execution, routing, concurrency and recovery selection: **32 passed** in 10.51 seconds. The preceding wider execution/hardening selection passed **33 tests**. Python compilation and changed-file whitespace checks passed.

```powershell
.\services\ai-core\venv\Scripts\python.exe -m pytest tests/test_execution_recovery.py tests/test_semantic_chat_routing.py tests/test_router_direct_actions.py tests/test_router_concurrency.py tests/test_phase1_isolation.py -q --disable-warnings --maxfail=3
.\services\ai-core\venv\Scripts\python.exe scripts/verify_phase1_local.py --output docs/baseline/concurrent-NEW-RUN-3b.json
```

## Remaining measured limitations

`docs/baseline/outcomes-phase1-recovery-2026-10-20-3b.json` repeats all five frozen cases on 3B under the original bounded conditions: 2,048-token context, 512-token generation cap, eight action iterations, twelve tool calls, no retries, and a 90-second process cap. It reports **1 passed, 4 failed**.

- Coding now produced a functionally correct artifact and finished COMPLETED.
- File summary still failed the independent test because the input fixture changed. Nexus nevertheless marked that task COMPLETED: the model's declared checks omitted the preservation requirement. This is a remaining false-completion problem.
- Browser, missing-file recovery and multi-step order processing did not complete their required outputs within the bounded action budget.

The independent harness rejected the false completion, and its disposable source copy prevented that benchmark trajectory from entering live training stores. Runtime-generated criteria alone are not sufficient proof that all user requirements were understood. Stronger goal-contract checks, source-preservation evidence, independent outcome verification and learning eligibility remain necessary in Phases 3 and 6. Do not treat current COMPLETED labels as sufficient for unattended general training.

Phase 1's basic isolation, scheduling, control and two-agent execution acceptance is satisfied. General autonomous competence remains incomplete. Phase 2 connects genuine teacher assistance; later learning phases must preserve the independent verification boundary.
