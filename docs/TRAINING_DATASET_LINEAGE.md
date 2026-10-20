# Training snapshot integrity and lineage

Implemented 2026-10-20. No training was launched during this work.

The trainer now validates a curated snapshot before creating a queued job, repeats validation at preflight, and checks again immediately before dataset consumption. Validation requires a schema 3.0.0 manifest, matching snapshot identity/train path, files inside the snapshot directory, exact SHA-256 byte hashes and row counts, unique source IDs across splits, complete manifest lineage, and currently eligible source trajectories. Each row's instruction, empty input, and tool-action output must match its reviewed source record. Revoked/missing approvals and changed source content prevent training.

The resolved snapshot ID is now propagated from automatic API selection into TrainingConfig. A successful check pins dataset_sha256 in the job; changed bytes cannot silently replace the submitted dataset. The worker parses the same in-memory bytes whose hash it checks. Snapshot IDs include random suffixes to avoid same-second overwrite. Windows JSONL output now uses explicit LF line endings, fixing a mismatch between the old hash calculation and physical CRLF bytes. Existing mismatched snapshots must be curated again.

TrainingConfig defaults to Nullpk 3B. Unreviewed manual datasets require the explicit allow_unreviewed_dataset API/config flag; they are hash-pinned but intentionally do not claim reviewed lineage. Normal UI training uses curated snapshots. No automatic legacy JSONL fallback was reintroduced.

Validation: 102 selected tests passed before adding one additional split-overlap regression. All seven focused lineage tests passed, including the added duplicate train/validation source-ID case. Tests exercise modified bytes, revoked approval, forged output even after manifest-hash changes, mismatched IDs/paths, rejection before job scheduling, unique snapshot IDs, and manual byte pinning. No GPU training worker ran in these tests.

Limits: checks happen at admission, preflight, and data loading; revocation after training starts does not interrupt an already-running job. The local approval store remains the trust source, not a signed external attestation. Snapshot review evidence still has the semantic limitations documented in the admission/review notes. Evaluation and adapter-promotion gates remain separate work.
