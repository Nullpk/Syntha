# Action evidence and approval resume repair

Task `task_d350b1c79aac` contained two completed steps but zero tool invocations/results. Its first decision was an incomplete shell invocation, followed by prose describing an action. The prose fallback classified that as FINAL_ANSWER. Empty step checks then passed vacuously, producing green steps; the final verifier correctly rejected the empty execution history.

The repair:
- Native decoding uses a JSON decision schema with registered tool names and named argument objects. FINAL_ANSWER is unavailable before execution or independently checkable artifact criteria exist.
- Unstructured descriptive text becomes bounded protocol repair feedback, not completion.
- Empty step verification fails immediately and feeds a concrete missing-evidence message back into the decision loop. The final verifier remains strict.
- Successful approved calls record their output as observations and resume the same step for further action/inspection; authorization no longer completes the entire step automatically.
- Plans without independent artifact checks retain the full user objective in an explicit final work/inspection step, including after replanning.
- Objective-relevant tool catalog entries and discovery instructions appear early in the executor context.

Validation: 49 tests passed across action evidence, execution recovery, agent runtime, planner recovery, MCP discovery/approval, skills, teacher assistance, and router concurrency. The file workflow mock now declares its actual expected output artifact.

The live Nullpk 3B diagnostic for `make shoe in rhino` returned a structured `mcp_status` call with `server_id: rhino`. No calls were dispatched by that diagnostic. Its report is `docs/baseline/rhino-action-decision-2026-10-21.json`; reproduce with `scripts/check_live_action_decision.py` using the app venv. This proves a structured next-action response, not successful modeling or printable shoe geometry. These are general runtime repairs, not additional weight training.
