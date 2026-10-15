from typing import List, Set
from .provenance import TrainingExample

class Deduplicator:
    """
    Performs exact hash deduplication and n-gram similarity checks to prevent
    redundant demonstration bloating.
    """
    def __init__(self, n_gram_size: int = 3, similarity_threshold: float = 0.85):
        self.n_gram_size = n_gram_size
        self.similarity_threshold = similarity_threshold

    def _get_ngrams(self, text: str) -> Set[str]:
        words = text.lower().split()
        if len(words) < self.n_gram_size:
            return set(words)
        return {
            " ".join(words[i:i + self.n_gram_size])
            for i in range(len(words) - self.n_gram_size + 1)
        }

    def _jaccard_similarity(self, s1: Set[str], s2: Set[str]) -> float:
        if not s1 or not s2:
            return 0.0
        intersection = len(s1.intersection(s2))
        union = len(s1.union(s2))
        return intersection / union if union > 0 else 0.0

    def deduplicate(self, examples: List[TrainingExample]) -> List[TrainingExample]:
        seen_hashes: Set[str] = set()
        seen_ngram_sets: List[Set[str]] = []
        unique_examples: List[TrainingExample] = []

        for ex in examples:
            h = ex.content_hash or ex.compute_hash()
            if h in seen_hashes:
                continue

            # Semantic near-duplicate check
            current_ngrams = self._get_ngrams(ex.instruction)
            is_near_dup = False
            for prev_ngrams in seen_ngram_sets:
                sim = self._jaccard_similarity(current_ngrams, prev_ngrams)
                if sim >= self.similarity_threshold:
                    is_near_dup = True
                    break

            if is_near_dup:
                continue

            seen_hashes.add(h)
            seen_ngram_sets.append(current_ngrams)
            unique_examples.append(ex)

        return unique_examples

deduplicator = Deduplicator()
