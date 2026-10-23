# Real local learning practice collection

2026-10-21. `scripts/collect_learning_examples.py` runs three authored file-practice missions through the running app's normal planning/execution APIs using Nullpk 3B. Each uses a fresh dedicated workspace, exact caller-owned output expectations, a protected input, and a no-extra-files check. These practice tasks do not import or reuse the frozen candidate-evaluation cases. Teacher assistance is disabled for this local-only collection.

Run from the repository root with a fresh report path:

```powershell
.\services\ai-core\venv\Scripts\python.exe scripts/collect_learning_examples.py --output docs/baseline/new-learning-practice.json
```

Workspaces remain under `.nexus/learning-practice` for inspection. A reviewable success requires runtime completion, passing physical-file contract checks, and one persisted local trajectory containing outcome evidence with training approval and consent still false. The script never reviews records, curates a dataset, trains weights, or promotes an adapter. It records failures, saves progress after each mission, and cancels unfinished work owned by the collection on timeout or exit from a mission. HTTP request timeouts during task creation can leave an unstarted task whose ID the client did not receive; the script does not claim recovery of such unknown tasks.

The initial report, `baseline/learning-practice-2026-10-21.json`, recorded 0/3 successes. It exposed a Windows file-tool defect: text writes translated requested LF bytes into CRLF. `write_file` now preserves the caller's line endings. It also exposed malformed model-produced verification rules. Planning and replanning now validate rule schemas, give the local model the validation error and one chance to repair the complete plan, then fail if it remains invalid. This changes schema handling, not task answers or literal expected values. The continuous runtime entry point also now forwards caller-owned file contracts correctly.

`baseline/learning-practice-v2-2026-10-21.json` retains the fresh run after those fixes. Its successes are real local execution examples pending review, not proof of learned weights, generalization, or improvement against a candidate baseline. The small authored batch does not establish a sufficient training corpus. Successful artifact creation can still be followed by a failed redundant preservation/verification step in a model-generated plan; those tasks remain failures and are excluded from successful learning capture.

Validation: 105 selected regression tests passed, followed by nine file-contract tests including the newly added continuous-entry forwarding case. Line-ending tests cover both explicit LF and CRLF. Planner tests cover correction with validation feedback and bounded failure on repeated malformed rules. No training or promotion was launched.

Final live result: 1/3 fresh missions completed with independent contract evidence and exactly one unapproved local trajectory; the other two remained failed. The backend was healthy after collection, all collection tasks were terminal, and the current training-eligible count remained zero.
