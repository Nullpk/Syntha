# Advanced Multi-Tier Memory Architecture

## 1. Memory Tiers
Nexus separates user memory into four functional tiers stored in an indexed local SQLite database:

1. **Working Memory (`WORKING`):**
   - Transient scratchpad for the active session and current task.
   - Automatically pruned or consolidated upon task completion.
2. **Episodic Memory (`EPISODIC`):**
   - Historical task executions, verified tool actions, and previous session outcomes.
3. **Semantic Memory (`SEMANTIC`):**
   - Durable user preferences, facts, project conventions, and domain guidelines.
4. **Procedural Memory (`PROCEDURAL`):**
   - Reusable parameterized workflows, step-by-step skills compiled by The Forge, and verified command recipes.

## 2. Integrated Knowledge Graph
Beyond flat memory strings, Nexus extracts and stores an entity-relationship graph:
- **Entities:** Extracted people, projects, tools, frameworks, concepts (identified by deterministic hash IDs).
- **Relationships:** Directed edges representing dependencies, usage, or preferences (e.g. `User -> WORKS_ON -> Nexus`).

## 3. Memory API & Hybrid Search
- `POST /memory/add`: Store memory with explicit tier, context, provenance, and confidence score.
- `GET /memory/search`: Hybrid search combining SQLite **FTS5 BM25** ranking (weighted by `confidence` and `updated_at`) with `LIKE` substring fallback and optional scope filter.
- `PUT /memory/{id}`: Edit existing memory entry.
- `DELETE /memory/{id}`: Delete an entry.
- `GET /memory/graph`: Retrieve all entities and graph relationships.
- SQLite connections use `PRAGMA journal_mode=WAL` and `PRAGMA synchronous=NORMAL` for concurrent read/write throughput.
