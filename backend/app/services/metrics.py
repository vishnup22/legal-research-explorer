from __future__ import annotations

import math


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    hits = [chunk_id for chunk_id in retrieved[:k] if chunk_id in relevant]
    return len(set(hits)) / len(relevant)


def precision_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    """Relevant results out of k. A method that returns fewer than k is not scored on fewer."""
    if k <= 0:
        return 0.0
    return sum(1 for chunk_id in retrieved[:k] if chunk_id in relevant) / k


def mrr(retrieved: list[str], relevant: set[str]) -> float:
    for index, chunk_id in enumerate(retrieved, start=1):
        if chunk_id in relevant:
            return 1.0 / index
    return 0.0


def ndcg_at_k(retrieved: list[str], graded: dict[str, int], k: int) -> float:
    def dcg(ids: list[str]) -> float:
        total = 0.0
        for index, chunk_id in enumerate(ids[:k], start=1):
            gain = graded.get(chunk_id, 0)
            total += (2**gain - 1) / math.log2(index + 1)
        return total

    actual = dcg(retrieved)
    ideal = dcg(sorted(graded, key=lambda chunk_id: graded[chunk_id], reverse=True))
    if ideal == 0:
        return 0.0
    return actual / ideal
