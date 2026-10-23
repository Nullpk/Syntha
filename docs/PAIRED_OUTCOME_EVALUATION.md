# Paired outcome evaluation

The default `/forge/evaluate` flow now runs an isolated file-outcome evaluator. `/forge/promote` obtains a fresh report before applying promotion gates. Reports are retained under `services/ai-core/evaluation_reports` and listed by `GET /forge/evaluations`.

The frozen suite checks five file tasks: literal text, a nested output, overwriting stale content, preserving an input, and literal JSON. Each side runs twice at temperature zero, using the same workspace path reset between runs. Passing requires runtime completion, exact output contents, preserved input hashes, and no unexpected files. Both repetitions must pass. Inconsistent repetition results block promotion.

The worker runs in a disposable subprocess with scoped file tools, no teacher assistance, and no trajectory capture. It records the suite fingerprint, base and adapter hashes, repeated results, and independent artifact checks. The evaluation does not train or promote a model.

From the repository root, run a base self-check with a fresh output path:

```powershell
.\services\ai-core\venv\Scripts\python.exe scripts/run_outcome_comparison.py --output docs/baseline/new-self-check.json
```

Add `--adapter C:\path\to\adapter.gguf` to evaluate an actual candidate against the same base. The default base is Nullpk 3B. Promotion also requires a matching current adapter and base hash, positive improvement, no per-case regression, complete repeated evidence, and a successful runtime smoke test.

The retained `paired-outcomes-self-check-v4-2026-10-20.json` scored 5/5 on both sides with consistent repetitions. Both sides used the base weights: this validates the narrow evaluator path and does not demonstrate learning or candidate improvement. Earlier self-check reports remain as diagnostic history. The five-case suite and fixed single-step execution do not establish broad intelligence, planning quality, or statistical confidence. Signed report provenance and broader evaluations remain future work.

Validation: 145 selected regression tests passed. No training or promotion was performed.

Live verification (2026-10-21): backend healthy on Nullpk 3B with GPU acceleration; report listing returned three retained reports; an invalid candidate adapter was rejected with HTTP 400 before evaluation.
