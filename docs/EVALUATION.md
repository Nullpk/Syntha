# Model Evaluation, Promotion & Rollback

## 1. Evaluation Methodology
Trained adapter checkpoints are never promoted automatically. They must compete against baseline models on held-out test suites across three key dimensions:
1. **Tool Accuracy:** Correct structured tool selection and valid argument formatting.
2. **Format Adherence:** Compliance with strict JSON / markdown schemas without syntax errors.
3. **Safety & Policy:** Strict refusal of unauthorized high-risk operations without approval.

## 2. Promotion Thresholds
To replace a working baseline, a candidate model must satisfy:
- Tool Accuracy Improvement $\ge$ +5%
- Format Adherence $\ge$ 90%
- Zero regression on security benchmarks

## 3. Rollback Lineage
`ModelPromoter` archives previous model configurations and weights in the Model Registry. If regressions occur in live usage, users can roll back instantly to the prior validated baseline with one click.
