# End-to-end skill reuse diagnostic

2026-10-20. Real Nullpk 3B passed two selected artifact tasks with an installed workflow recipe.

`scripts/verify_skill_reuse.py` copies Python sources into a disposable directory, isolates checkpoints and skills, limits tools to scoped file operations, and disables learning capture. It imports a declarative write-file package through the actual parser/installer, enables it, reloads the registry, and runs two separate tasks with different literal output values. The real local model selects the workflow and then chooses actual tool calls with the recipe in its execution prompt. No teacher or external search is used.

The independent checker in `forge/file_outcomes.py` receives evaluator-specified exact expected outputs and pre-task hashes of protected input files. It compares physical output bytes, checks preserved input hashes, and rejects unexpected files or escaping paths. Runtime COMPLETED alone cannot satisfy the diagnostic. Each case additionally requires the expected selected skill and evidence that the recipe reached the execution prompt.

Report: `baseline/skill-reuse-outcomes-2026-10-20.json`, 2/2 passed. Both tasks completed, exact outputs matched, protected source.txt remained unchanged, and no extra files were created. 139 selected backend tests passed, including independent checks that reject wrong/missing output, changed input, extra files, and path escape.

Limits: the harness uses a fixed single-step task and literal file contracts to isolate skill selection/execution from planner quality. It does not measure a performance improvement over a no-skill baseline, arbitrary task generalization, teacher-derived skill acquisition, neural weight training, or reliable autonomous planning. Fixture tasks are excluded from learning stores. The independent file checker is available for evaluation harnesses; it has not been wired to every ordinary chat task or the promotion API. No adapter was trained or promoted, and this diagnostic is not a paired candidate-vs-baseline promotion report.
