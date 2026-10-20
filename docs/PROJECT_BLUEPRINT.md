# Nexus enhancement blueprint

## Purpose

Build an increasingly capable local model through real work: multiple local agents perform different tasks concurrently, ask a teacher when blocked, capture verified demonstrations, and learn to solve similar tasks independently. World-class intelligence is the long-term ambition; measured capability growth and reduced teacher dependence are the engineering targets.

One teacher demonstration may support immediate memory or skill reuse. Generalized ability in model weights must be demonstrated on unseen tasks; one example does not guarantee it.

## Working rules

- Complete phases in order. Each phase produces a reviewable implementation and evidence that its completion checks pass.
- Keep existing user changes intact. Record the baseline before implementation.
- Keep memory retrieval, reusable skills, trained weights, benchmark eligibility, and actual deployment distinct in status reporting.
- Never count a teacher answer as task success until the outcome has been verified.
- Preserve a working baseline and a rollback path throughout the project.
- Introduce new infrastructure only when the next completion check requires it.

## Phase 0 — Establish the baseline

Status (20 October 2026): core baseline recorded in `docs/baseline/`. Frontend and Rust checks passed; 22 focused backend tests and 10 harness scoring/isolation tests passed. The corrected bounded 1.5B outcome run produced 0 passed, 4 failed, 1 approval-blocked. Gemini is configured in the running backend. The full suite, peak memory measurements, and external teacher inference remain unverified. See OUTCOME_FINDINGS_2026-10-20.md before starting Phase 1.

Deliverables:
- Record current frontend, backend, and Rust check results, including unavailable dependencies and existing failures.
- Record model identity, active deployment, training hardware, installed runtime dependencies, and available teachers without exposing credentials.
- Create a small frozen benchmark covering file work, coding, browser work, recovery, and planning. Define observable success criteria and isolated test workspaces.
- Record local-only task success, teacher calls, latency, and resource usage. Include simple deterministic tasks before more complex tasks.

Completion check: results can be reproduced from documented commands, and no claimed capability depends solely on UI text or a mock.

## Phase 1 — Isolate agents and control local inference

Status (20 October 2026): basic acceptance passed and changes are active in the live backend. Two real 3B jobs created correct outputs in separate workspaces and finished COMPLETED; an ordinary language file request also passed live. Latest focused run: 32 tests passed. Broader frozen tasks remain 1/5, including a known false completion when a preservation requirement was omitted from model-generated criteria. See `docs/PHASE1_COMPLETION.md` for evidence and the limits of this milestone; general learning eligibility is not established.

Deliverables:
- Replace mutable global provider selection during task execution with task-scoped provider, model, policy, history, workspace, and cancellation context.
- Introduce a task supervisor that tracks running jobs, prevents duplicate execution, captures background failures, and recovers interrupted work.
- Put local generation behind a bounded queue or inference service. Start with serialized engine access; multiple agents can overlap tool work while generation is scheduled.
- Coordinate engine loading, generation, adapter changes, and shutdown. Add resource limits and explicit backpressure.
- Ensure pause, cancellation, and resume affect the live execution context, including inner action loops.

Likely code: agent/runtime.py, agent/orchestrator.py, providers/nullpk_provider.py, main.py.

Completion check: two tasks with different contexts run concurrently without mixing models, messages, results, or cancellation; duplicate run requests do not execute twice; model reload cannot interrupt an active generation unsafely.

## Phase 2 — Connect genuine teacher assistance

Deliverables:
- Connect executor REQUEST_TEACHER to a real teacher-service call using the existing escalation policy and configured teacher selection.
- Pass the objective, relevant observations, failed actions, and specific question; return structured guidance to the same local agent.
- Route blocked actions, repeated failures, and exhausted recovery through an explicit escalation decision rather than depending only on a generated marker.
- Persist escalation history, request identity, teacher/model identity, usage, cost where available, and outcome.
- Limit repeated consultation for the same unresolved problem; apply timeout, retry, and budget policies. Teacher unavailability produces an honest blocked or failed state.
- Resume local execution with the received guidance and verify the actual result.

Likely code: agent/executor.py, agent/teacher_controller.py, agent/recovery.py, agent/models.py, agent/checkpoints.py.

Completion check: an integration scenario fails locally, calls the configured teacher, receives guidance, resumes locally, and produces a verified artifact. Local-only policy makes zero teacher calls.

## Phase 3 — Capture trustworthy learning examples

Deliverables:
- Use one canonical trajectory schema for student attempts, teacher guidance, tool calls, observations, final artifacts, and verification evidence.
- Correct provenance labels and preserve the actual student and teacher identities.
- Separate verified, failed, inconclusive, and review-required records. Preserve failures for diagnosis without treating them as successful targets.
- Apply consent eligibility, secret filtering, deduplication, quality checks, and model compatibility checks before training eligibility.
- Convert demonstrations into the same action/decision format consumed by the executor; avoid teaching only retrospective tool-output logs.
- Create immutable dataset snapshots with lineage and separate train, validation, and test groups. Group task variants to reduce leakage.

Likely code: forge/trajectories.py, forge/distillation.py, forge/dataset.py, agent/verifier.py.

Completion check: a real verified teacher-assisted run produces a traceable training example; unverified or ineligible examples are excluded; train/test task families do not overlap.

## Phase 4 — Reuse learned solutions immediately

Deliverables:
- Retrieve relevant verified experience before planning and before escalation.
- Connect compiled skills to the agent's available actions with parameter validation, applicability checks, and result verification.
- Scope memories to their workspace and task context; share eligible general skills explicitly.
- Fall back to ordinary reasoning or teacher assistance when retrieved guidance is irrelevant or execution fails.
- Report whether a result used memory, a compiled skill, or a trained adapter.

Completion check: repeat a previously solved task with different valid parameters and teacher access disabled; succeed through verified reuse without hardcoding the original artifact or answer.

## Phase 5 — Automate training under resource limits

Deliverables:
- Add a persistent learning controller: collecting -> eligible -> queued -> training -> evaluating -> rejected/staged -> deployed/rolled_back.
- Trigger jobs from configurable data-quality and data-volume thresholds, resource availability, and cooldowns; prevent duplicate training on the same snapshot.
- Train a candidate from the intended base/current lineage and preserve earlier capabilities through curated replay examples and evaluation.
- Coordinate training with inference resource use. Handle out-of-memory, cancellation, process restart, and unsupported hardware explicitly.
- Record dataset hash, base checkpoint, configuration, adapter artifacts, losses, and job lineage. Loss decrease alone is not evidence of improved task ability.

Likely code: forge/trainer.py, forge/training_worker.py, forge/training_config.py, forge/hardware_planner.py, new persistent learning controller.

Completion check: eligible captured data automatically produces a real adapter with changed trainable weights, without freezing agent execution; insufficient hardware leaves a clear queued or blocked state.

## Phase 6 — Prove improvement and deploy safely

Deliverables:
- Evaluate baseline and candidate in equivalent isolated environments with teachers disabled and retrieval settings controlled.
- Execute benchmark actions and verify artifacts and outcomes, rather than relying on keywords or syntax alone.
- Test unseen variants of newly learned skills plus a frozen regression suite for older capabilities.
- Define minimum improvement, regression tolerance, resource, and latency gates before running comparisons. Report sample counts and uncertainty.
- Convert and validate the actual adapter, require a successful runtime smoke test, and deploy through an atomic manifest update at a safe inference boundary.
- Verify loaded adapter identity and perform a post-deployment probe. Roll back on load failures or failed probes.
- Report eligibility, promotion, and runtime activation as separate states; correct research-cycle promotion reporting.

Likely code: forge/evaluator.py, forge/promotion.py, forge/lora_converter.py, providers/nullpk_provider.py, research/experiment_agent.py.

Completion check: candidate beats the recorded baseline on held-out tasks without unacceptable regressions, is actually loaded by the runtime, and can be rolled back to the previous working deployment.

## Phase 7 — Add coordinated multi-agent work

Deliverables:
- Build on isolated independent tasks to add parent/child agents, explicit delegation, bounded concurrency, dependency tracking, and result handoffs.
- Add workspace isolation or file ownership/locking where agents share artifacts.
- Coordinate exclusive resources such as a shared browser session, desktop input, CAD application, or GPU.
- Give each agent its own budgets, checkpoints, teacher history, and learning records.
- Let agents retrieve shared verified knowledge while preserving task-specific context boundaries.

Completion check: at least three agents perform different tasks with overlapping execution; one can consult a teacher while the others continue; conflicting operations are serialized or rejected clearly; final combined results are verified.

## Phase 8 — Make progress visible and repeat the loop

Deliverables:
- Show active agents, task dependencies, inference queue, teacher consultations, and recovery state.
- Show verified learning examples, dataset versions, training jobs, benchmark comparisons, and the adapter actually loaded.
- Track local-only completion rate, teacher calls per verified task, repeat-task independence, regressions, latency, and resource consumption.
- Use observed failures to propose the next training curriculum; require verified evidence before claiming capability gains.
- Run a complete acceptance scenario from local failure through teacher help, training, deployment, and a successful unseen local-only variation while another agent works.

Completion check: the dashboard agrees with persisted records and runtime state, and the complete learning cycle is reproducible.

## Implementation sequence

Start with Phase 0, then Phase 1. The first functional milestone is two isolated local agents running safely. The next milestone is one of those agents receiving genuine teacher help and finishing its task. The final core milestone is a measured capability improvement deployed back into the local runtime.

Do not begin broad UI expansion until the corresponding backend state is reliable. Update this blueprint with implementation evidence and remaining issues as phases are completed.
