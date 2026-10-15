# 🔬 Nexus AI Model Research Laboratory Report
*Generated: 2026-10-15 15:45:32 UTC*

## 1. Active Model Lineage & Hardware Baselines
| Model ID | Base Model | Parameter Count | Quantization | License | Target RAM |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **nullpk-3b** | `Qwen/Qwen2.5-3B-Instruct` | 3.09B | `Q4_K_M` | Apache-2.0 | ~2200 MB |
| **nullpk-1.5b** | `Qwen/Qwen2.5-1.5B-Instruct` | 1.54B | `Q4_K_M` | Apache-2.0 | ~1400 MB |
| **nullpk-3b-lora-tool-v1** | `Qwen/Qwen2.5-3B-Instruct` | 3.09B + 16.8M trainable | `Q4_K_M (Base) + FP16 (Adapter)` | Apache-2.0 | ~N/A MB |

## 2. Scientific Hypotheses & Verified Findings
| ID | Title | Target Metric | Baseline | Measured | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `hyp-01-tool-distill` | **Verified Tool Trajectory Distillation** | `tool_use_accuracy_pct` | 45.0% | 75.0% | `confirmed` |
| `hyp-1792078947` | **Verified Tool-Use Adaptation for Compact Architecture** | `tool_use_accuracy_pct` | 25.0% | In Progress% | `formulated` |
| `hyp-1792078985` | **Verified Tool-Use Adaptation for Compact Architecture** | `tool_use_accuracy_pct` | 25.0% | In Progress% | `formulated` |
| `hyp-1792079020` | **Verified Tool-Use Adaptation for Compact Architecture** | `tool_use_accuracy_pct` | 25.0% | In Progress% | `formulated` |
| `hyp-1792079045` | **Verified Tool-Use Adaptation for Compact Architecture** | `tool_use_accuracy_pct` | 25.0% | In Progress% | `formulated` |
| `hyp-1792079096` | **Verified Tool-Use Adaptation for Compact Architecture** | `tool_use_accuracy_pct` | 25.0% | 100.0% | `confirmed` |
| `hyp-1792079132` | **Verified Tool-Use Adaptation for Compact Architecture** | `tool_use_accuracy_pct` | 25.0% | 100.0% | `confirmed` |

## 3. Pareto Frontier Analysis
**Optimal Models Under Resource Constraints:**
`nullpk-3b`, `nullpk-1.5b`, `nullpk-3b-lora-tool-v1`

**Recommendations:**
- Candidate 'nullpk-3b' is on Pareto frontier with 75.0% task success at 2200.0 MB VRAM and 180.0 ms latency.
- Candidate 'nullpk-1.5b' is on Pareto frontier with 60.0% task success at 1400.0 MB VRAM and 180.0 ms latency.
- Candidate 'nullpk-3b-lora-tool-v1' is on Pareto frontier with 75.0% task success at 2200.0 MB VRAM and 180.0 ms latency.

## 4. Experiment Registry (2 Experiments Logged)
All experiments carry immutable cryptographic manifest hashes and hardware snapshots.