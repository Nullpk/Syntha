# Nexus Permission Engine

## 1. Principles
- **Least Privilege:** Tools declare minimal required permissions (e.g. `file.read`, `file.write`, `cmd.exec`, `cad.inspect`).
- **No Implicit Root:** System prompts never grant root or administrative rights. All security rules are enforced in native Python/Rust logic.
- **Interactive Approvals:** The desktop UI renders modal approval prompts when sensitive or high-risk tools are requested.

## 2. Permission Tiers
| Tier | Description | Approval Policy |
| :--- | :--- | :--- |
| `READ_ONLY` | Non-mutating data queries (read file, list dir, STL mesh inspect) | Allowed in all active modes |
| `LOW_RISK_WRITE` | Local file write inside project root | Allowed in Autonomous mode; prompted in Assist mode |
| `SENSITIVE` | Terminal execution, network fetch, CAD script run, MCP call | Requires user approval in Supervised mode |
| `HIGH_RISK` | Destructive operations, recursive delete, system reconfig | Always requires user confirmation |

## 3. Execution Modes
- **Assist Mode:** Answers user queries, formulates plans, suggests commands without executing sensitive tools.
- **Supervised Agent Mode:** Runs read-only and low-risk tools autonomously; pauses on sensitive operations and emits an `ApprovalRequest` to Mission Control.
- **Autonomous Scoped Mode:** Executes authorized workflows within designated workspace boundaries up to a strict step and budget ceiling.
- **Training Observation Mode:** Executes approved tasks while logging state changes to The Forge for procedural distillation.
