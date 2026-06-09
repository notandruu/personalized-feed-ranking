"""
Ranking evaluation metrics: NDCG@K, MRR, Precision@K, Recall@K.
All functions take a relevance list where 1 = relevant, 0 = not relevant,
in the order items were ranked (position 0 = top-ranked).
"""

import math


def dcg_at_k(relevance: list[int], k: int) -> float:
    """Discounted Cumulative Gain at K."""
    total = 0.0
    for i, rel in enumerate(relevance[:k]):
        if rel > 0:
            total += rel / math.log2(i + 2)  # log2(rank + 1), rank is 1-indexed
    return total


def ideal_dcg_at_k(relevance: list[int], k: int) -> float:
    """IDCG: DCG of the perfectly ranked list."""
    ideal = sorted(relevance, reverse=True)
    return dcg_at_k(ideal, k)


def ndcg_at_k(relevance: list[int], k: int) -> float:
    """Normalized DCG at K. Returns 0 if no relevant items exist."""
    idcg = ideal_dcg_at_k(relevance, k)
    if idcg == 0.0:
        return 0.0
    return dcg_at_k(relevance, k) / idcg


def mrr(relevance: list[int]) -> float:
    """Mean Reciprocal Rank — reciprocal of rank of first relevant item."""
    for i, rel in enumerate(relevance):
        if rel > 0:
            return 1.0 / (i + 1)
    return 0.0


def precision_at_k(relevance: list[int], k: int) -> float:
    """Fraction of top-K items that are relevant."""
    if k == 0:
        return 0.0
    hits = sum(relevance[:k])
    return hits / k


def recall_at_k(relevance: list[int], num_relevant: int, k: int) -> float:
    """Fraction of all relevant items captured in top-K."""
    if num_relevant == 0:
        return 0.0
    hits = sum(relevance[:k])
    return hits / num_relevant
