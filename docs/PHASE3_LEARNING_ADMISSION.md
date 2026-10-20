# Phase 3: learning-data admission

2026-10-20. This implements the first admission gate, not the complete training pipeline.

Problems found: legacy DistillationEngine capture labeled all callers cloud_teacher; local autonomous completion produced duplicate records; tool-success verification automatically appended training JSONL; dataset curation relied on success/consent flags; automatic training could fall back to legacy flat files.

Changes:
- Autonomous completion records one trajectory with executing model identity and local/cloud_model/teacher_assisted provenance. Teacher consultation details remain separate from the student's tool steps. New records are diagnostic and not training-approved or consent-eligible by default.
- Trajectory steps retain success/error_code. Records retain outcome evidence and explicit training approval. Missing approval in legacy records defaults false.
- Legacy capture is diagnostic only, does not append JSONL, and uses unknown source unless the caller supplies provenance. Browser calls supply local source; actual conversational teacher calls supply cloud_teacher identity. No teacher reply is treated as verified objective success.
- Dataset curation requires VERIFIED_SUCCESS, verification_passed, explicit consent and approval, outcome evidence, a known source, and nonempty all-successful steps. Teacher-assisted records additionally require an answered consultation. Recovered failures are conservatively excluded for now.
- Reviewed records can now be persisted without duplication. The review endpoint accepts explicit training_approved, consent_eligible, and outcome_evidence; existing status-only reviews do not automatically approve training.
- Newly curated snapshots are schema 3.0.0. Missing manifest versions remain legacy 2.0.0. Automatic train selection excludes legacy snapshots and no longer falls back to distillation_pairs.jsonl. Background fine-tuning builds a current curated snapshot. Explicit user-supplied dataset paths remain a manual training route.
- Forge's example count reflects eligible examples rather than every diagnostic record.

Validation: 87 selected tests passed, including prior Forge, routing, teacher, pending-search, and runtime coverage. New admission tests cover missing consent/approval/evidence, unknown provenance, failed or unobserved steps, teacher consultation requirements, legacy records, explicit empty sources, review persistence, and no legacy JSONL append.

Read-only live inventory in baseline/learning-admission-audit-2026-10-20.json: 139 records, zero eligible, zero unreadable. All 139 remain preserved; historical provenance labels are not silently rewritten because their true source cannot be reconstructed safely from labels alone. No weights trained and no adapter promoted.

Remaining: review UI exposing evidence and explicit approval; goal contracts independent of model plans (including input preservation); privacy/secret scanning beyond current redaction; adjudicating legacy records; recording non-success terminal runs consistently; quality evaluation, dataset lineage at trainer entry, and deployment gates. Explicit approval plus evidence is a conservative first gate, not proof of independent semantic verification. Automatic self-training should not be enabled yet.
