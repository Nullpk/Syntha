# Planner verification schema repair

The reported `make shoe in rhino` failure occurred before tool execution: the model emitted the unsupported `window_open` verification rule, and its single repair failed again.

Changes:
- Initial planning and replanning request JSON-schema-constrained output with supported filesystem checks and required check parameters.
- Application inspection belongs in explicit success criteria and actual MCP tool actions, rather than fabricated verifier types.
- Malformed/truncated plans enter the bounded repair path instead of silently becoming an unverified generic step.
- Step success criteria survive checkpoint storage and reach the executor prompt.
- Planning instructions precede the catalog; objective-relevant catalog entries appear first.

Validation: 20 tests passed across learning collection recovery, execution recovery, and agent runtime. Includes unsupported-rule schema rejection, replanning constraints, malformed-plan repair, and success-criteria persistence/executor delivery.

Live Nullpk 3B diagnostic used the exact objective and actual tool catalog, executing no application tools. Schema validation succeeded. However, the resulting plan only opened Rhino; this is not evidence of successful shoe modeling or reliable task reasoning. No geometry was created. The saved diagnostic is `docs/baseline/rhino-planner-schema-2026-10-21.json`. Improving complete task planning remains necessary; this change does not represent additional weight training or candidate promotion.

Reproduce read-only diagnostic:

```powershell
services/ai-core/venv/Scripts/python.exe scripts/check_live_plan.py 'make shoe in rhino' --output docs/baseline/rhino-planner-diagnostic.json
```
