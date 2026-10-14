# Behavioral Evaluation and Adapter Promotion

## 1. Principles
- **No Superficial Substring Matching:** Models are evaluated on observable behavior (accurate tool selection, valid argument schemas, code AST compilation without syntax errors, and multi-step execution).
- **Zero Train/Eval Contamination:** `DatasetCurator` enforces strict cluster-aware deduplication. Evaluated test cases are held-out and never overlap with training examples. For very small sample sizes (< 4 items), statistical evaluation is disabled rather than duplicating data.
- **Truthful Metrics:** Nexus never displays arbitrary "intelligence percentages". Evaluation reports show exact test case pass counts, accuracy percentages, tool failure counts, and latency measurements.

## 2. Evaluation Categories
1. **Tool Selection:** Does the model pick the correct registered tool?
2. **Argument Schema Validity:** Are required parameters present and typed correctly?
3. **Code Syntax Verification:** Does generated Python code parse cleanly into an AST without syntax errors?
4. **CAD Workflow Verification:** Does the model query live MCP status or issue valid CAD operations?
5. **Multi-Step Execution & Recovery:** Can the model complete multi-step tasks without crashing?

## 3. Promotion Gates & Rollback
Before a candidate model or adapter can be deployed to live inference:
1. **Weights Validation:** `AdapterValidator` confirms the existence and integrity of `adapter_config.json` and non-trivial `adapter_model.safetensors` (> 100 KB).
2. **Regression Gate:** Candidate accuracy must not be lower than the current baseline (`regression_detected == False`).
3. **Threshold Gate:** Candidate accuracy improvement must meet or exceed `min_improvement_pct`.
4. **Rollback:** `ModelPromoter.rollback()` restores the exact previous deployment configuration from audit history.
