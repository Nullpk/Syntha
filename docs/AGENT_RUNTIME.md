# Autonomous Agent Runtime Architecture

## 1. Overview
The Nexus Agent Runtime executes multi-step objectives using an explicit, deterministic state machine with structured tool calling, verification gates, and checkpoint persistence.

## 2. State Machine
```text
           [ CREATED ]
                │
                ▼
           [ PLANNING ]
                │
                ▼
            [ READY ]
                │
                ▼
 ┌─────────►[ RUNNING ]──────────┐
 │              │                │
 │              ├─► WAITING_FOR_APPROVAL
 │              ├─► WAITING_FOR_RESOURCE
 │              ├─► RETRYING
 │              ├─► RECOVERING
 │              ├─► PAUSED
 │              │
 │              ▼
 └─────── [ VERIFYING ]
                │
        ┌───────┴───────┐
        ▼               ▼
   [ COMPLETED ]    [ FAILED ]
```

## 3. Core Components
- **`TaskOrchestrator` (`orchestrator.py`):** Manages task lifecycle, transitions, step budgets, and cancellation.
- **`StepExecutor` (`executor.py`):** Dispatches structured tool calls through the `ToolDispatcher`.
- **`OutcomeVerifier` (`verifier.py`):** Validates post-execution state (file existence, test passing, CAD geometry).
- **`RecoveryManager` (`recovery.py`):** Handles transient failures, exponential backoff, and alternative plans.
- **`CheckpointManager` (`checkpoints.py`):** Persists incremental task states to disk, allowing interrupted workflows to resume cleanly across restarts.

## 4. Mission Control Integration
The desktop UI communicates with the runtime via `/agent/tasks` endpoints:
- `POST /agent/tasks`: Create task with objective, workspace, model, and mode.
- `POST /agent/tasks/{id}/run`: Transition to RUNNING and stream execution events.
- `POST /agent/tasks/{id}/pause`: Pause execution at the next safe step boundary.
- `POST /agent/tasks/{id}/cancel`: Abort execution and rollback transient changes.
- `POST /agent/tasks/{id}/approvals/{approval_id}/respond`: Resolve interactive user approvals.
