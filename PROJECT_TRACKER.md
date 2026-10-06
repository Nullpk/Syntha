# Nexus AI - Project Tracker

This document tracks the progress, completed milestones, and upcoming tasks for the Nexus AI project. It will be updated continuously as we progress through development.

## 🎯 Current Status: Preparing for Milestone 2

### ✅ Completed Work

**Milestone 1: Foundation & Scaffold**
- [x] Defined complete technical architecture (`ARCHITECTURE.md`).
- [x] Defined core database schemas and security model.
- [x] Created Architecture Decision Records (`docs/architecture/decisions/`).
- [x] Scaffolded root directory structure for monorepo.
- [x] Initialized pnpm workspaces and package.json.
- [x] Scaffolded React/TypeScript frontend (`apps/desktop`) using Vite.
- [x] Installed Tauri CLI and API dependencies in the frontend.
- [x] Scaffolded Python AI Core (`services/ai-core`) and created `requirements.txt`.
- [x] Set up Python virtual environment and installed AI dependencies (FastAPI, Llama-cpp, ChromaDB, etc.).
- [x] Configured `.gitignore` for Node, Python, and Tauri.
- [x] Initialized Git repository and committed the initial skeleton.

### 🚧 Upcoming Work (To-Do List)

**Milestone 2: Database & Core UI**
- [ ] Initialize Tauri Rust backend properly using `cargo tauri init` (needs manual setup or `tauri-cli` running).
- [ ] Set up local SQLite database connection in Rust core (using `rusqlite` or `sqlx`).
- [ ] Create initial database migrations (conversations, messages, projects).
- [ ] Design and implement the basic React Desktop UI layout (Sidebar, Chat Window, Settings).
- [ ] Establish Tauri IPC (Inter-Process Communication) between React and Rust.

**Milestone 3: Provider Abstraction**
- [ ] Set up Python FastAPI server in `services/ai-core`.
- [ ] Implement `LLMProvider` interface in Python.
- [ ] Create OpenAI-compatible adapter.
- [ ] Create Ollama/llama.cpp local provider adapter.
- [ ] Connect Rust core to Python API to stream chat to the UI.

**Milestone 4: Workspaces & Basic RAG**
- [ ] Implement Workspace/Project selection UI.
- [ ] Create Python logic for document chunking and metadata extraction.
- [ ] Integrate local vector store (ChromaDB or LanceDB).
- [ ] Implement semantic search / retrieval for chat context.

**Milestone 5: MCP & Tools**
- [ ] Build `MCPManager` in Rust/Python.
- [ ] Connect to standard local MCP servers (stdio).
- [ ] Expose MCP tools to the local and cloud LLMs.

**Milestone 6: Memory & Router**
- [ ] Implement memory extraction and consolidation loop.
- [ ] Implement Intelligence Router logic (deciding local vs cloud).

**Milestone 7: Advanced Automation**
- [ ] Build Task Planner for multi-step tasks.
- [ ] Integrate browser automation capabilities (Playwright).
- [ ] Add explicit computer control capabilities.

---

*Last Updated: 2026-10-07*
