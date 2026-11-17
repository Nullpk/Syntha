# Nexus AI: The Self-Training Local Intelligence OS

## A. System Architecture & Core Philosophy

The true, ultimate purpose of Nexus AI is **Continuous Self-Training and AI Distillation**. 

Nexus AI is designed to build and refine the **world's smallest, most powerful personalized Local LLM**. It does this through an automated feedback loop:
1. You interact with your Local LLM by default.
2. When the Local LLM gets stuck, fails a task, or encounters a domain it doesn't understand, the system seamlessly falls back to a massive cloud model (GPT-4, Claude, or Gemini).
3. The cloud model successfully reasons through the problem and executes the necessary commands/steps.
4. Nexus AI silently captures this successful trajectory, strips out the bloat, and converts it into synthetic training data (Instruction-tuning / DPO pairs).
5. The local LLM continuously trains itself on this data in the background.

Over time, your Local LLM absorbs the specific operational capabilities of GPT/Claude without absorbing the bloated general knowledge of the internet.

### Core Components

1. **Desktop UI (Tauri + React/TypeScript)**: The user-facing presentation layer.
2. **Rust Core (Tauri Backend)**: High-performance system layer handling OS interactions, file system, and data capture.
3. **Python AI Core**: Specialized ML backend handling RAG, model routing, and the **Distillation Pipeline**.
4. **Intelligence Router**: Evaluates tasks. Tries local first; if confidence is low or execution fails, triggers the Cloud Fallback Protocol.
5. **Distillation Engine (The Forge)**: Captures successful Cloud LLM trajectories, formats them into high-quality training datasets, and queues local fine-tuning jobs (LoRA/QLoRA).
6. **Agent Runtime**: Manages autonomous task execution, planning, and tool invocation.
7. **Context Engine**: Assembles optimal context for the LLM based on memory, files, and current state.

### Architecture Diagram

```mermaid
graph TD
    User([User]) <--> UI[Desktop UI - React/TS]
    UI <-->|Tauri IPC| RustCore[Rust Core]
    
    subgraph Rust Core
        DB[(SQLite / Local Store)]
        Perms[Permission Engine]
        SecureStore[Secure Key Storage]
        OSInt[OS / FS Integration]
        MCP[MCP Manager]
        RustCore <--> DB
        RustCore <--> Perms
        RustCore <--> SecureStore
        RustCore <--> OSInt
        RustCore <--> MCP
    end
    
    RustCore <-->|gRPC / HTTP API| PythonCore[Python AI Core]
    
    subgraph Python AI Core
        Router[Intelligence Router]
        Agent[Agent Runtime]
        MemEngine[Memory & Context Engine]
        RAG[RAG & Embeddings]
        ProviderMgr[Provider Manager]
        PythonCore <--> Router
        Router <--> Agent
        Router <--> MemEngine
        MemEngine <--> RAG
        Router <--> ProviderMgr
    end
    
    ProviderMgr <--> LocalLLM[Local LLM - Ollama/vLLM]
    ProviderMgr <--> CloudLLM[Cloud LLM - OpenAI/Anthropic/Gemini]
    
    Agent <--> MCP
    Agent <--> OSInt
```

---

## B. Repository Architecture

```text
nexus-ai/
├── apps/
│   └── desktop/                 # Tauri application
│       ├── src/                 # React frontend
│       └── src-tauri/           # Rust backend
├── services/
│   └── ai-core/                 # Python AI service
│       ├── agents/              # Agent runtime and loops
│       ├── context/             # Context engine
│       ├── memory/              # Memory management
│       ├── models/              # Provider adapters
│       ├── rag/                 # Vector DB and embeddings
│       ├── router/              # Intelligence router
│       ├── skills/              # Reusable skills
│       └── tools/               # Local tools
├── packages/
│   ├── shared/                  # Shared TS types and utilities
│   ├── protocol/                # IPC/RPC definitions
│   └── ui/                      # Reusable UI components
├── crates/
│   ├── automation/              # Rust OS automation
│   ├── permissions/             # Rust permission engine
│   ├── secure-store/            # Rust secret management
│   └── system-info/             # Rust hardware detection
├── docs/                        # Project documentation
│   └── architecture/
│       └── decisions/           # ADRs
└── scripts/                     # Build and utility scripts
```

---

## C. Database Architecture

We use SQLite with a migration system.

### Key Tables

*   `users`: Local user profile.
*   `conversations`: Chat sessions (id, title, project_id, created_at, updated_at).
*   `messages`: Individual messages (id, conversation_id, role, content, provider, model, created_at, tokens).
*   `projects`: Workspaces (id, name, path, instructions).
*   `memories`: Semantic memories (id, content, type, confidence, created_at, embedding_id).
*   `documents`: Indexed files (id, path, hash, project_id, modified_at).
*   `document_chunks`: RAG chunks (id, document_id, content, embedding_id).
*   `providers`: Configured model providers.
*   `models`: Available models and their roles.
*   `tasks`: Autonomous tasks (id, goal, status, created_at).
*   `audit_logs`: System actions (id, action, status, details, timestamp).

### Vector Database

Using a simple local vector store (e.g., LanceDB or SQLite Vector) integrated alongside the relational data.

---

## D. Internal Protocol

*   **UI <-> Rust Core**: Tauri IPC commands (async/await) and events for streaming.
*   **Rust Core <-> Python Core**: Fast HTTP/REST or gRPC on localhost. Rust manages the Python process lifecycle.
*   **Python Core <-> LLMs**: Standardized internal `LLMProvider` interface calling out to respective HTTP APIs or local sockets.
*   **Python Core <-> MCP**: Python delegates MCP tool execution requests back to Rust (or connects directly if using stdio subprocesses managed by Python, though Rust is better for process management).

---

## E. Security Model

*   **Permissions**: Granular capabilities (e.g., `filesystem.read`, `terminal.execute`). The Rust core enforces these before any action is taken. The user is prompted for unapproved actions.
*   **Sandboxing**: Tool execution is isolated. Terminal commands run in restricted subprocesses where possible.
*   **Secrets**: OS Keychain (Windows Credential Manager via `keyring` crate) is used. Keys are never stored in SQLite plaintext.
*   **Prompt Injection Defense**: External content (RAG, web, tools) is explicitly marked with Delimiters in the prompt. The system instructions strictly prioritize user commands over retrieved context.
*   **Audit Logs**: All state-changing tools (writes, deletes, executions) log to `audit_logs`.

---

## F. MVP (Phase 1) Definition

**Version 0.1 Must Include:**
1. Tauri desktop shell with React UI.
2. Local SQLite database for conversations.
3. Provider abstraction (OpenAI-compatible, Ollama).
4. Model selector and streaming chat UI.
5. Basic project workspaces (select a folder).
6. Basic RAG (index text/markdown files in project).
7. MCP Client (connect to a local stdio server).
8. Secure API key storage.
9. Settings pane.

---

## G. Implementation Roadmap

*   **Milestone 1: Foundation & Scaffold** - Repository structure, Tauri app init, Python service skeleton, shared types.
*   **Milestone 2: Database & Core UI** - SQLite integration, basic chat interface, layout.
*   **Milestone 3: Provider Abstraction** - Python LLM interfaces, Ollama/OpenAI connections, streaming to UI.
*   **Milestone 4: Workspaces & Basic RAG** - Project selection, simple document chunking, semantic search.
*   **Milestone 5: MCP & Tools** - Connect to external MCP servers, expose tools to the LLM.
*   **Milestone 6: Memory & Router** - Basic long-term memory, routing logic to select models.
*   **Milestone 7: Advanced Automation** - Agents, Task Planner, Browser automation.

---

## H. Nexus V4 — Ultimate Intelligence Engine & Model Research Laboratory

Nexus V4 elevates Nexus AI from an agent desktop into an empirical AI research laboratory and autonomous self-training platform for developing compact, highly optimized local models (**Nullpk**).

```mermaid
graph TD
    subgraph SystemB [System B: Agent OS & Teacher Mode]
        AgentLoop[Autonomous Agent Runtime]
        ClaudeHooks[Claude Code / Teacher Hooks]
        MCPProxy[Shared MCP Proxy]
        Verifier[Solution & Artifact Verifier]
        AgentLoop --> Verifier
        ClaudeHooks --> Verifier
        MCPProxy --> Verifier
    end

    subgraph IntelligentData [Intelligent Data Engineering]
        Verifier --> Prov[Provenance & Consent Tracker]
        Prov --> Scrub[Recursive Secret Scrubber]
        Scrub --> Dedup[Exact & 3-Gram Deduplicator]
        Dedup --> Decontam[Zero-Contamination Leakage Guard]
        Decontam --> Snap[Immutable Dataset Snapshots]
    end

    subgraph SystemA [System A: Nexus Research Engine]
        Snap --> Trainer[SFT / QLoRA Pipeline]
        Snap --> DPO[Preference & Reward Learning]
        Trainer --> Cand[Candidate Model / Adapter]
        DPO --> Cand
        Budget[Resource & Hardware Budget Guard] -.-> Trainer
        
        Cand --> Bench[Frozen Benchmark Suites]
        Baseline[Baseline Nullpk Model] --> Bench
        
        Bench --> Analyzer[Pareto Frontier & Improvement Gate]
        Analyzer --> Reg[Model Lineage Registry & Rollback]
        Analyzer --> Tracker[Cryptographic Experiment Tracker]
        Analyzer --> Reports[Empirical Markdown Reports]
    end
```

### Core Architecture Components

1. **Nexus Model Research Laboratory (`nexus_ai/research/`)**:
   - `model_registry.py`: Model lineage tracking (`base_architecture`, `base_model`, `tokenizer`, `parameter_count`, `quantization`, `license`, SHA-256 artifact hash).
   - `model_profiler.py`: Empirical measurement of active VRAM, system RAM, token generation latency, and throughput.
   - `benchmark_registry.py`: Frozen benchmark suites across `tool_use`, `coding`, `reasoning`, `mathematics`, `cad`, and `safety`.
   - `benchmark_runner.py`: Independent evaluation engine checking actual AST execution, JSON tool parameters, and containment.
   - `performance_analyzer.py`: Multi-dimensional Pareto frontier analysis and deployment promotion gate.
   - `hypothesis_manager.py`: Hypothesis lifecycle tracking (`FORMULATED` -> `RUNNING` -> `CONFIRMED` / `REFUTED`).
   - `resource_budget.py`: Strict hardware budgeting safeguarding RTX 4060 class GPUs (8GB VRAM / 32GB RAM).
   - `experiment_tracker.py`: Immutable experiment manifests with cryptographic hashes.
   - `experiment_agent.py`: Autonomous researcher orchestrating hypothesis verification cycles.
   - `research_reports.py`: Automated synthesis of scientific Markdown and JSON reports.

2. **Intelligent Data Engineering (`nexus_ai/research/data/`)**:
   - `provenance.py`: Comprehensive metadata tracking `source_type`, `source_model`, `task_category`, `consent_status`, and `verification_evidence`.
   - `quality_filter.py`: Recursive regex secret scrubber (redacting API keys, Bearer tokens, private paths) and triviality rejection.
   - `deduplication.py`: Dual-phase exact SHA-256 and Jaccard n-gram semantic deduplication.
   - `contamination_detector.py`: Cross-compares training examples against held-out benchmark tasks to enforce zero test leakage.
   - `dataset_builder.py`: Builds immutable versioned datasets with 80/20 train/eval splits and SHA-256 manifests.

3. **Distillation & Training (`nexus_ai/research/distillation/`, `training/`)**:
   - `teacher_registry.py`: Manages frontier teachers (Claude 3.5 Sonnet, GPT-4o, Gemini 1.5 Pro) with token cost estimation.
   - `solution_verifier.py`: Validates tool registrations against `ToolRegistry` and compiles Python ASTs.
   - `knowledge_distiller.py`: Records verified teacher trajectories into consented training sets.
   - `preference_training.py`: Generates DPO pairs (chosen vs. rejected) from verified success vs. failure trajectories.
   - `reward_training.py`: Provides deterministic unit test and tool syntax reward signals.

4. **Desktop Research Laboratory (`ForgeView.tsx`)**:
   - Integrated tab navigation: Research Overview, Experiment Laboratory, Frozen Benchmarks, Model Lineage, Trajectories, Skills, and Training.
   - Live hardware VRAM monitoring, Pareto frontier visualization, and one-click benchmark runs.

5. **Milestone 1 Verified Research Result**:
   - **Hypothesis**: Verified tool-use adaptation improves frozen tool-use accuracy by >= 40% without increasing latency.
   - **Baseline Score**: 25.0% (1/4 tasks passed on `tool_use_frozen_v1`).
   - **Candidate Score**: 100.0% (4/4 tasks passed).
   - **Improvement Delta**: +75.0% accuracy improvement.
   - **Contamination**: 0% (zero overlap between training demonstrations and frozen benchmark).
   - **Hardware Efficiency**: Constant VRAM (~2200 MB) and zero latency regression.
   - **Gate Decision**: Model promoted to lineage registry with immutable hash.

---

## I. External MCP Bridge, Performance & Intelligence Upgrades (V7.2)

1. **External Forge MCP Server (`nexus_ai/mcp/server.py`) & HTTP Importer**:
   - Exposes Nexus Forge over stdio JSON-RPC 2.0 (`python -m nexus_ai.mcp.server`) with `nexus_record_trajectory`, `nexus_compile_skill`, `nexus_list_skills`, and `nexus_list_trajectories` so external agents (Antigravity, Claude Desktop, Cursor) can feed verified workflows directly into Nullpk's learning pipeline.
   - Added `POST /forge/trajectories/import` in `main.py` and `api.importForgeTrajectory()` in the desktop client.
2. **Inference & Runtime Speed Upgrades**:
   - `NullpkProvider` defaults to `n_ctx=8192` and `n_batch=512`, enables `flash_attn=True` on GPU-capable builds, and attaches a 256 MB `LlamaRAMCache` prefix cache.
   - `CapabilityRegistry.is_hardware_feasible()` caches `HardwareDetector.detect()` with a 60s TTL; `/rag/index` and `/rag/search` run via `asyncio.to_thread(...)`; SQLite stores use `PRAGMA journal_mode=WAL`.
   - Desktop UI lazy-loads secondary views via `React.lazy()` + `<Suspense>` and wraps `<App />` in an `ErrorBoundary`.
3. **Hybrid Memory, Semantic Tool Selection & Context Safety**:
   - `MemoryManager.search_memory()` combines SQLite **FTS5 BM25** ranking with `confidence` weighting and `LIKE` substring fallback.
   - `ToolRegistry.search_tools()` ranks registered and MCP tools by relevance to `task.objective + step.description` while preserving core system tools.
   - `ContextEngine` escapes `<untrusted_reference_document>` tag breakouts and compacts evicted turns into a rolling summary.

