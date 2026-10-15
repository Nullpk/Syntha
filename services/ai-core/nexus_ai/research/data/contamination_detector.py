import logging
from typing import List, Set, Dict, Any
from .provenance import TrainingExample
from nexus_ai.research.benchmark_registry import BenchmarkTask, benchmark_registry

logger = logging.getLogger("nexus.research.data.contamination")

class ContaminationDetector:
    """
    Prevents data leakage into training sets by detecting 3-gram and 5-gram
    overlap against frozen evaluation benchmarks.
    """
    def __init__(self, registry=None, ngram_size: int = 4, threshold: float = 0.5):
        self.registry = registry or benchmark_registry
        self.ngram_size = ngram_size
        self.threshold = threshold

    def _extract_ngrams(self, text: str) -> Set[str]:
        words = text.lower().split()
        if len(words) < self.ngram_size:
            return set(words)
        return {
            " ".join(words[i:i + self.ngram_size])
            for i in range(len(words) - self.ngram_size + 1)
        }

    def check_contamination(
        self,
        examples: List[TrainingExample]
    ) -> tuple[List[TrainingExample], List[Dict[str, Any]]]:
        benchmark_tasks = self.registry.get_all_tasks()
        bench_ngrams = [
            (t.id, self._extract_ngrams(t.prompt)) for t in benchmark_tasks
        ]

        clean_examples: List[TrainingExample] = []
        contaminated_reports: List[Dict[str, Any]] = []

        for ex in examples:
            ex_ngrams = self._extract_ngrams(ex.instruction)
            is_contaminated = False
            flagged_task_id = None
            max_sim = 0.0

            for task_id, b_ngrams in bench_ngrams:
                if not b_ngrams or not ex_ngrams:
                    continue
                intersection = len(ex_ngrams.intersection(b_ngrams))
                sim = intersection / len(b_ngrams)
                if sim > max_sim:
                    max_sim = sim
                    flagged_task_id = task_id

                if sim >= self.threshold:
                    is_contaminated = True
                    break

            if is_contaminated:
                contaminated_reports.append({
                    "example_id": ex.example_id,
                    "flagged_task_id": flagged_task_id,
                    "ngram_similarity": round(max_sim, 3),
                    "instruction": ex.instruction
                })
                logger.warning(
                    f"Contamination detected: Example {ex.example_id} leaked benchmark {flagged_task_id} (sim: {max_sim:.2f})"
                )
            else:
                clean_examples.append(ex)

        return clean_examples, contaminated_reports

contamination_detector = ContaminationDetector()
