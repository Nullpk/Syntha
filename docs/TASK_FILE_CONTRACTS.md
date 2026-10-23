# File outcome contracts for missions

2026-10-21. Mission Control's New Mission form now accepts a workspace folder and an optional exact file outcome. Specify the relative output path, literal expected contents (including newlines), and existing relative input paths whose bytes must remain unchanged. Describe those requirements in the mission objective as well. The form rejects extra output files; the API can explicitly permit them.

The runtime captures protected input hashes and the initial file list before planning. Expectations persist through task checkpoints and are separate from model-generated verification rules. Final verification independently reads physical files and compares contents and protected input hashes. A failed contract blocks task completion even when tool calls reported success. A passing contract does not override failed tool or step checks. The task details expose the check results.

Successful completed runs are captured in Forge with the independent check evidence. They still require explicit review, training consent, and approval before curation. No historical records are retroactively verified or approved. Failed contracts remain visible on the task and do not create successful training examples.

API: `POST /agent/tasks/create` accepts this optional field alongside an existing `workspace_root` and the ordinary objective:

```json
{
  "file_outcome_contract": {
    "expected_outputs": {"result.txt": "Expected literal content"},
    "protected_inputs": ["source.txt"],
    "reject_extra_files": true
  }
}
```

Paths must remain inside the workspace. Contracts require at least one output, reject overlapping protected/output paths, allow at most 32 outputs and 64 protected inputs, and limit expected contents to 128 KiB total. Use a dedicated small task folder; initial inventory and file hashing are synchronous. Existing unprotected files are not guaranteed unchanged. Contracts check final state, not transient writes, and do not establish semantic correctness for arbitrary coding, search, or browser tasks. Ordinary chat requests do not infer literal contracts automatically.

Validation includes a scripted provider driving real file tools and runtime completion/capture: exact outputs pass and wrong outputs fail despite successful writes. Other tests cover changed inputs, extra files, workspace changes, checkpoint persistence, invalid paths, conflicting paths, missing inputs, and content-size bounds. This is implementation verification, not a real Nullpk learning or training result. Browser visual QA remains unavailable because local browser use is disabled in Work settings.

Final validation: 96 selected backend regression tests passed; frontend production build, Python compilation, and diff whitespace checks passed. No real training example was approved and no training or promotion was launched.
