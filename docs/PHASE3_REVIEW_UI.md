# Evidence review UI

Implemented 2026-10-20 in Forge > Trajectories.

Each card shows the recorded objective, actual status, executing model, provenance, step results, teacher consultations, prior review time, and server-computed exclusion reasons. Execution details expand without executing any content. No unsupported secret-scrubbing or artifact-hash claims are displayed. Overview labels now distinguish recorded runs from training-eligible examples; the actual stats endpoint counts eligible examples.

Review controls:
- Save without training approval: requires written observed outcome evidence and records verified outcome, but leaves training approval false.
- Approve for training: additionally requires explicit permission checkbox and server eligibility checks. Successful approval permits dataset curation; it never launches training.
- Reject: revokes outcome verification and training approval.

The backend review service rejects unknown statuses, blank success evidence, missing consent, unknown source, failed/unobserved execution, and incomplete teacher-assisted provenance. It works on a copy and persists only a valid review. Review timestamp and redacted evidence are saved. The UI uses the returned server record and displays failures without optimistically marking approval. Existing legacy records are not silently upgraded.

Validation: 96 selected backend tests passed, including new review-state, admission, rejection, nonmutation-on-error, and consent/evidence tests plus prior runtime/routing coverage. TypeScript and Vite production build passed with the existing dynamic-import warning. Browser visual inspection was attempted twice, including after the user attached Browser, but the tool reported local browser use disabled in Work settings. No alternate browser-control path was used. No user records were approved or rejected, and no model training was started.

Remaining: visual interaction verification when browser access is enabled, pagination/filtering for older records, reviewer identity/audit history, independently specified goal contracts, and explicit handling of recovered failed steps. This review UI does not make legacy trajectories trustworthy or train model weights by itself.
