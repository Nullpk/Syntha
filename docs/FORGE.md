# The Forge — Self-Improving Learning Pipeline

## 1. Vision & Purpose
The Forge transforms Nexus into a truly self-improving system by converting verified teacher model executions into reusable procedural skills and curated fine-tuning datasets for local models.

## 2. Four-Level Learning Hierarchy
1. **Level 1 — Episodic Retrieval:** Indexing verified task histories for context retrieval in similar tasks.
2. **Level 2 — Procedural Skill Compilation:** Synthesizing repeatable tool sequences into parameterized skill recipes.
3. **Level 3 — Preference Memory:** Storing explicit user adjustments and preferences as durable semantic memory.
4. **Level 4 — Parameter Fine-Tuning:** Training local QLoRA adapters on curated, verified datasets.

## 3. Trajectory Recording & Curation
- **Verification Requirement:** Only tasks classified as `VERIFIED_SUCCESS` are eligible for training data. Tasks with failures, unverified outcomes, or simulated results are rejected.
- **Privacy & Secret Redaction:** Trajectories automatically sanitize API tokens, passwords, and sensitive credentials.
- **Dataset Splitting:** Trajectories are partitioned into 80/20 train/evaluation splits, ensuring zero data leakage for subsequent model evaluation.
