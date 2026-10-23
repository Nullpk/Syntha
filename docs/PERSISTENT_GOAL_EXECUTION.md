# Persistent goal execution and recovery

Nexus now keeps a task running through recoverable outcome failures instead of requiring another `next` message. This implements the persistent-objective, evidence, continuation, and explicit stop principles described in [OpenAI Docs: Using Goals in Codex](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex). It is an adaptation for Nexus's local runtime, not a claim of exact Codex equivalence or model parity.

Behavior:
- Keep the same task ID, original objective, caller output contract, final constraints, model selection, tool observations, and cumulative execution budgets.
- On failed step/outcome verification, persist the failed attempt and replan toward the original objective, then continue automatically.
- Route model-requested replanning through the same supervisor. It cannot bypass recovery or no-progress limits.
- Retry transient network/time errors; change the plan for validation/permanent failures rather than repeating the same step.
- Repair malformed initial model plans through the bounded objective recovery path.
- Reserve teacher guidance at most once, and only for a task where teacher assistance was already explicitly enabled.
- Preserve user approval requirements and rejected decisions. Pause/cancel during recovery prevents further execution.
- Stop after the configured recovery budget (default three), repeated lack of new observable results (default two), or the original task limits. A stop is not completion.
- Count active execution and recovery time across attempts without charging time spent awaiting human approval.
- Keep recent observations ahead of the full catalog, prioritize newest feedback, and bound observation text.
- Carry caller-owned exact output requirements into recovery step checks; the model cannot weaken them to mere file existence.
- Escalate repeated identical completion claims without execution progress rather than wasting every step round.
- Mission Control shows recovery history, and polling preserves the selected task while refreshing its state.

Validation:
- 64 tests passed across continuation, action evidence, execution recovery, runtime, planner recovery, MCP/approval, skills, teacher assistance, and router concurrency.
- End-to-end deterministic test executed real file tools: wrote incorrect content, failed the independent caller contract, replanned, wrote the correct content, and completed the original task without another user turn.
- Tests cover malformed planning, weakened repair criteria, self-requested replan loops, cancellation, rejected approval, pause during replanning, cumulative budgets, and one-use teacher assistance.
- Desktop TypeScript/Vite production build passed. Existing bundle-size/dynamic-import warnings remain. Native UI visual inspection was unavailable in this session.

Live local-model evidence:
- `scripts/check_live_goal_recovery.py` injected a known wrong initial file result, then delegated recovery to the running Nullpk 3B. Only isolated file tools were available. No training trajectories were recorded.
- The final diagnostic made two native calls, continued into recovery, then stopped truthfully at its deliberately configured one-recovery limit when the model asked for another plan without performing a corrective tool action.
- The output remained incorrect. This is evidence that bounded continuation and stopping work; it is NOT evidence of successful local-model reasoning or a completed shoe.
- Report: `docs/baseline/live-goal-recovery-2026-10-21.json`.
- The earlier diagnostic exposed the separate self-replan path consuming its iteration budget; its report is retained at `docs/baseline/live-goal-recovery-before-replan-limit-2026-10-21.json`.

Nullpk's tool choice, plan quality, and reliable CAD outcome validation still need improvement. No model weights or active adapters were changed by this runtime repair.
