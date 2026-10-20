# Phase 0: reproducible baseline

Run from the repository root using the project's existing Python environment.

```powershell
.\services\ai-core\venv\Scripts\python.exe scripts/collect_baseline.py --output docs/baseline/inventory-NEW-RUN.json
npm run desktop:build
.\services\ai-core\venv\Scripts\python.exe -m pytest tests -q --disable-warnings --maxfail=10
Push-Location apps/desktop/src-tauri
cargo check --locked --offline
Pop-Location
```

Use a new inventory filename for each run. The collector records package versions, model sizes, saved deployment, Git state, GPU information, and a SHA-256 fingerprint of the frozen task suite. It does not import the application, load models, call teachers, or inspect credential stores. A missing Python distribution is a package metadata result, not definitive proof that the module cannot be imported.

## Outcome benchmarks

`frozen_tasks_v1.json` defines five held-out cases with fixtures and independent completion criteria. The outcome harness runs the real orchestrator and local provider against these cases:

```powershell
.\services\ai-core\venv\Scripts\python.exe scripts/run_outcome_baseline.py --output docs/baseline/outcomes-NEW-RUN.json --model nullpk-1.5b --timeout 90
.\services\ai-core\venv\Scripts\python.exe -m pytest tests/test_outcome_baseline.py -q
```

Each case uses a disposable source copy and workspace, no copied credentials, no teacher provider, no retrieval, and no active adapter. File tools and loopback browser fixture tools are available; shell/system tools are excluded. The current baseline uses a 2,048-token context, 512-token generation cap, eight action iterations, twelve tool calls, no step retries, and a 90-second process limit. These bounded conditions must be reported with the scores. They do not represent an unrestricted test of everything the app can do.

The harness records model outputs, tool traces, artifact contents, runtime status, independent checks, and model/suite fingerprints. Source-copy learning records are discarded with the temporary directory; they never enter live training data. Peak memory remains uninstrumented and is null. Timeouts count as failed attempts; setup failures are reported separately as blocked. No capability score should be inferred from package availability, mocked tests, keyword matches, or an unexecuted case.

For each actual case run, create a fresh temporary workspace, populate its fixtures, disable teacher access, and record:

- Model file SHA-256, adapter identity, context/generation settings, retrieval/skill configuration, and task-suite SHA-256.
- Start/end times, tool trace, artifact checks, error details, and terminal status: PASS, FAIL, BLOCKED, or NOT_RUN.
- Teacher call count, elapsed time, peak process memory and GPU memory, with unavailable measurements recorded as null.
- A local-only success rate with an explicit denominator, plus separate blocked and unexecuted counts.

Use isolated disposable processes for generated code and enforce timeouts. Serve browser fixtures on an ephemeral loopback port and close the server after the case. Do not mix benchmark cases into training data. Later task variants require a new version rather than changing this frozen version.

The first inventory is a readiness record. The first outcome run was exploratory and omitted browser interaction tools; use the corrected `outcomes-2026-10-20-1.5b-v2.json` for the complete measured run. The corrected browser case exposes navigation, click, DOM, accessibility, and snapshot tools as well as the legacy browser tools.

Teacher configuration can be checked through the running app's authenticated `/config` endpoint without storing its session token or masked key hints in the report. Configuration is separate from actual external inference. Phase 0 remains open until remaining readiness measurements are recorded. Agent isolation in Phase 1 must not be presented as completed by these baseline files.
