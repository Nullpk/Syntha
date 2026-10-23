# Backend responsiveness recovery

2026-10-21. The previous development launcher held port 8000 through a reload supervisor, but both health and authenticated requests timed out. Read-only process stacks showed the supervisor waiting for file changes and its worker idle in the Windows event loop. This narrows the failure to the running reload path; it does not establish the precise underlying Windows socket/event-loop defect.

`services/ai-core/run.py` now starts a single serving process by default and defers the full application import to that process. This avoids initializing native/database resources in a reload supervisor. Set the process environment variable `NEXUS_BACKEND_RELOAD=1` to explicitly opt into development reload. Tauri sidecars always use the single-process path. Windows Proactor event-loop support for subprocess tools is retained.

Startup no longer kills a PID from a stale file or terminates arbitrary processes found on port 8000. A port conflict fails with an actionable error. Shutdown removes the PID file only when it still names the current process. The PyInstaller spec explicitly includes the dynamically imported application module; the packaged executable was not rebuilt in this step.

After checking there were no active stored tasks or training jobs, only the identified stalled Nexus supervisor and its reload worker were stopped. The updated launcher restored service. Initial measured response times: health 125 ms, dataset preview 32 ms, evaluation history 15 ms, task listing 16 ms. The new contract field was verified in the running API schema. Twelve concurrent health probes completed, with a maximum of 766 ms in this small check.

Live admission checks confirmed that an invalid file contract returns HTTP 400 without creating a task. A second launcher was refused while the first remained healthy. The preview returned 163 records and zero training-eligible examples; three evaluation reports remained available. No training, approval, or promotion was performed.

Validation: 59 selected backend tests passed, including five launcher tests covering conflict refusal, PID ownership, default single-process startup, explicit reload, and sidecar behavior. This is a short recovery check, not a long-duration stability guarantee. Source changes now require restarting the backend unless explicit development reload is enabled.
