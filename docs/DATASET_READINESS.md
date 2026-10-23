# Dataset readiness

2026-10-21. Forge Overview now previews current training eligibility before curation. `GET /forge/dataset/preview` reports record counts, overlapping exclusion reasons, normalized-objective duplicate counts, and the planned training/validation/test sizes. Preview does not approve records, write snapshots, or start training. The Curate Dataset button stays disabled when no eligible examples are available. Readiness refreshes after review and curation.

Preview and curation now consider all stored records rather than only the recorder's default 100-record page. Eligibility rules remain unchanged. Curation still validates current approvals independently; preview is informational and can become stale if records change.

Both paths share split-count logic. Four or more unique examples reserve at least one validation and one test example. Smaller datasets use training only and explicitly disable dataset statistical evaluation. Split ratios must be strictly between zero and one. Duplicate matching uses normalized objective text, not an embedding-based semantic similarity model.

The curation UI now reads the actual nested snapshot response and shows its ID and training count. Its obsolete score/maximum-example arguments were removed because the endpoint did not apply them. Training fallback and promotion from Forge use Nullpk 3B.

Read-only audit: 163 records, zero eligible. All 163 lack explicit training approval and outcome evidence; other exclusion reasons overlap. No records were approved, no snapshot was created, and no training was launched. Suitable real runs must be reviewed with actual outcome evidence before they can enter a training snapshot.

Validation: focused tests cover preview/snapshot agreement, no-write preview, duplicate accounting, overlapping exclusions, invalid ratios, small datasets, and records beyond the default page. Frontend production build passed. Visual browser verification is unavailable because local browser use is disabled in Work settings.

Final validation: 64 selected regression tests passed. Live API checks timed out against the existing app-managed backend, so endpoint verification on that running instance remains incomplete. No backend process was stopped.
