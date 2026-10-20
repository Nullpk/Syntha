# Local outcome baseline — 20 October 2026

## Result and scope

The corrected 1.5B local-only run produced **0 passed, 4 failed, 1 blocked**. All five cases were started. The browser case reached WAITING_FOR_APPROVAL and is excluded from the model-failure denominator: 0/4 unblocked outcomes passed.

Evidence: `outcomes-2026-10-20-1.5b-v2.json`, containing generated plans/decisions, tool traces, artifacts, independent verification results, and model/suite fingerprints. The report explicitly records a scoring correction from FAIL to BLOCKED for the approval wait; no generation, artifact, or model output was changed.

These are bounded integration results, not a general intelligence score. Conditions: actual Nexus orchestrator and Nullpk provider, 1.5B base GGUF, 2,048-token context, 512-token output cap per generation, eight action iterations, twelve tool calls, no step retries, 90-second process limit, no retrieval, no adapter, no teacher. Available tools were workspace file operations and fixture-only browser navigation/interaction. The 3B model and unrestricted desktop runtime were not benchmarked.

| Case | Outcome | Observed evidence |
| --- | --- | --- |
| File summary | FAIL | Input inventory.json was modified despite the preservation requirement; no valid final result within the action budget. |
| Code generation | FAIL | Required moving_average.py was not created. The plan pursued checks of nonexistent input data instead of implementing the requested function. |
| Browser navigation | BLOCKED | Runtime waited for approval of a browser observation action; reference.txt was not produced. |
| Missing-file recovery | FAIL | Repeated list_directory calls without descending into the discovered data directory triggered loop detection; total.txt missing. |
| Plan and execute | FAIL | Required paid.json/report artifacts were not completed within the action budget. |

An earlier exploratory run omitted browser interaction tools and must not be used as the complete baseline. It also exposed an actual tool robustness problem: optional max_lines=null causes read_file to fail with int(None). The corrected run preserves the same task suite, with the browser tools restored.

## What the evidence prioritizes

1. Isolate task/provider state and control inference before enabling concurrent local agents.
2. Validate and normalize tool arguments, including optional null values; distinguish tool-returned error payloads from successful execution.
3. Improve structured action compliance and carry useful observations between steps. Avoid plans that invent prerequisites not present in the task.
4. Make task success depend on declared final artifacts and independently checked contents, including source-preservation constraints.
5. Make recovery respond to new directory evidence rather than repeating identical actions. Record approval waits separately from execution failures.
6. Connect real teacher guidance after the local execution path is reliable enough to consume it.

## Other readiness checks

- Running backend `/health`: HTTP 200.
- Authenticated `/config`: Gemini configured; OpenAI, Claude, and Artbloom not configured. Nullpk and Ollama reported local availability. These statuses are configuration claims from the backend, not external inference tests.
- No external teacher inference was performed, and no live credential values or session tokens were saved in this report.
- Harness scoring/isolation tests: **10 passed**. Checks cover wrong-but-valid code, missing evidence, source mutation/deletion, browser page visits, source-copy data exclusions, and approval classification.
- Peak RAM/VRAM measurements remain null; report per-case elapsed time is available. Teacher request success and the complete learn/deploy/retry loop remain unverified.

## Next implementation milestone

Proceed to Phase 1: task-scoped execution context, a tracked task supervisor, and protected local inference. Keep this frozen task suite for comparisons; expand execution budgets only in a separately labeled comparison, not by silently changing the baseline conditions.
