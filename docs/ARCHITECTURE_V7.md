# Nexus AI Architecture V7: Unified Autonomous Execution, Hardening & Zero-Mock Intelligence

## 1. Architectural Principles
1. **Local-First & Hardware-Bound**: Primary execution targets local consumer hardware (NVIDIA RTX GPUs with 16GB–32GB host RAM). GPU offloading is dynamically monitored; VRAM allocations and KV-cache sizes respect physical thresholds.
2. **Authoritative Enforcement & Fail-Closed Boundaries**: Every state-changing tool invocation (filesystem write, command execution, external network, browser navigation) routes through the authoritative `SecurityPolicy` and `PermissionManager`. Out-of-workspace escapes immediately fail closed.
3. **Genuine Verification Over Textual Heuristics**: An agent cannot declare success based on string matching or self-reported tool outputs. Verification checks physical file creation, schema validity, AST syntax correctness, and domain-specific state transitions.
4. **Zero Fabricated Telemetry**: Fixed token counters, dummy training losses, simulated benchmark improvements, and mock API returns are strictly eliminated. Real provider metrics are passed through; when estimated, metrics are explicitly tagged `estimated: True`.

## 2. High-Level System Architecture

```mermaid
graph TD
    UserRequest([User Request / Task]) --> IntentClassifier[Intent Classifier / Router]
    IntentClassifier -->|Direct Query| NullpkInference[NullPK Local Inference / Teacher Model]
    IntentClassifier -->|Multi-Step Task| AgentRuntime[Agent Execution Engine]
    
    subgraph Autonomous Runtime
        AgentRuntime --> Planner[Dynamic Planner]
        Planner --> PermissionEngine{Permission & Sandbox Policy}
        PermissionEngine -->|Authorized| ToolDispatcher[Authoritative Tool Dispatcher]
        PermissionEngine -->|Needs Approval| UserApproval[User Approval Required]
        UserApproval -->|Approved| ToolDispatcher
        
        ToolDispatcher --> BuiltinTools[Filesystem / System Tools]
        ToolDispatcher --> BrowserEngine[Nexus Browser / Playwright]
        ToolDispatcher --> McpBridge[Rhino / Fusion360 MCP Bridge]
        
        ToolDispatcher --> OutcomeVerifier{Independent Goal Verifier}
        OutcomeVerifier -->|Pass| NextStep[Advance Task Step]
        OutcomeVerifier -->|Fail| RecoveryEngine[Recovery & Replanner]
        RecoveryEngine --> AgentRuntime
    end
    
    OutcomeVerifier -->|Task Complete| TrajectoryRecorder[Verified Trajectory Recorder]
    TrajectoryRecorder --> TheForge[The Forge Distillation Engine]
    
    subgraph The Forge Continuous Learning
        TheForge --> DatasetCurator[Privacy & Redaction Filter]
        DatasetCurator --> QLoRATrainer[QLoRA Fine-Tuning Worker]
        QLoRATrainer --> LoRAConverter[Multi-Arch GGUF LoRA Converter]
        LoRAConverter --> Evaluator[16-Domain Behavioral Evaluator]
        Evaluator --> ModelPromoter{Model Promoter & Gating}
        ModelPromoter -->|Smoke Test Passed & No Regressions| ActiveDeployment[Atomic Deployment Manifest]
        ModelPromoter -->|Smoke Test Failed or Regression| RejectionRollback[Rejection & Rollback]
    end
```

## 3. Task State Machine Transitions
All autonomous operations adhere strictly to typed state transitions:
`CREATED` -> `PLANNING` -> `READY` -> `RUNNING` -> `WAITING_APPROVAL` -> `PAUSED` -> `RECOVERING` -> `REPLANNING` -> `VERIFYING` -> `COMPLETED` | `FAILED` | `BLOCKED` | `CANCELLED` | `INCONCLUSIVE`

- Tasks cannot transition to `COMPLETED` without verified evidence produced by `OutcomeVerifier`.
- Paused or crashed tasks retain persistent task state in SQLite and resume cleanly without duplicating non-idempotent operations.

## 4. Security Sandbox Infrastructure
- **Windows Job Object Limiter**: Enforces strict memory caps (512MB default), maximum 2 child processes, and `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` to prevent orphaned processes.
- **AST Security Analyzer**: Pre-scans all candidate Python code before subprocess invocation. Automatically rejects imports of `ctypes`, `subprocess`, `multiprocessing`, `socket`, `winreg`, and invocations of `eval()`, `exec()`, or `__import__()`.
- **Environment Sanitization**: Strips all sensitive credentials (`NEXUS_SESSION_SECRET`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `AWS_ACCESS_KEY_ID`, `GITHUB_TOKEN`, `HF_TOKEN`) before executing child processes.
- **SSRF Hardened Browser**: Nexus browser navigation strictly blocks IPv4 link-local cloud metadata addresses (`169.254.169.254`), Google cloud metadata (`metadata.google.internal`), credential-embedded URLs (`user:pass@`), and out-of-workspace `file:` URLs.
