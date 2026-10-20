# Phase 2: real teacher assistance

Implemented 2026-10-20.

- Autonomous tasks bind their teacher provider/model at creation. The existing training-mode toggle enables assistance; it remains disabled otherwise. Direct task creation also accepts `training_mode`, `teacher_provider_id`, and `teacher_model`.
- A student's REQUEST_TEACHER decision or BLOCKED state can invoke the selected provider. Guidance enters the same task's observations and the local model decides its next action.
- One consultation per task, 30-second timeout, 600 requested output tokens. A persisted reservation prevents duplicate consultations after retries/restarts, including uncertain interruptions. Gemini consultation requests disable SDK retries and fallback cascades.
- Consultation status, requested/actual model, guidance, usage, and sanitized failures persist in task checkpoints. Pausing/cancelling during the wait is preserved.
- Advice never changes a task to COMPLETED. Existing tool/artifact verification still applies.
- Chat conversation identity now reaches the task runtime.

Validation: 38 focused tests passed covering assistance, failures, timeouts, restart reservation, pause, blocked-student continuation, task isolation, routing, and execution recovery. A real configured Gemini `gemini-2.5-flash` request answered successfully; report: `baseline/phase2-teacher-smoke-2026-10-20.json`. The smoke test used synthetic context and did not capture training data. Gemini model inventory was also checked through the configured API.

Remaining: recover automatically from additional repeated-tool/verification failure paths; end-to-end local 3B artifact recovery with a real teacher; explicit ask-before-escalation UI; trustworthy learning-data eligibility (Phase 3). Current assistance requires the user's training-mode opt-in and does not claim model weight updates. Existing false-success/input-preservation and training provenance issues remain documented in Phase 1 completion notes. Do not enable automatic training from these trajectories yet.

Backend restarted and health verified: Nullpk 3B loaded, 8192 context, GPU acceleration active.

## Recovery diagnostic follow-up

Fixed a prompt-rendering bug: consultation observations stored `guidance`, but the student prompt still read the obsolete `note` field. The actual guidance/error now reaches the model, with regression coverage through `_decide_next_action`.

40 focused tests passed. `scripts/verify_teacher_recovery.py` runs in a disposable source copy with an isolated task database, scoped file tools, and training capture disabled. The initial blocker and single-step contract are test fixtures. Gemini receives fixture knowledge unavailable in the student objective, and the real Nullpk 3B must use its answer to write the exact artifact. The saved report `baseline/phase2-teacher-recovery-2026-10-20.json` shows one teacher consultation, one local model decision, correct file content, and COMPLETED status.

An earlier diagnostic attempt failed when the student requested a replan and generated malformed verification rules (a string instead of a list). That attempt terminated before report generation. A subsequent run passed; this is a successful diagnostic, not a measured reliability rate or proof of general intelligence. Replanning schema hardening and repeated-failure escalation remain open.
