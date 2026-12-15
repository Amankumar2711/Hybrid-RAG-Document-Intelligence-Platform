"""Retrieval and RAG answer quality metrics matching Section 11 of the blueprint."""

import math
from typing import Iterable, Sequence


def precision_at_k(retrieved_ids: Sequence[str], relevant_ids: Iterable[str], k: int = 5) -> float:
    """Fraction of top-K retrieved chunks that are relevant."""
    if k <= 0:
        return 0.0
    rel = set(relevant_ids)
    top = list(retrieved_ids)[:k]
    if not top:
        return 0.0
    hits = sum(1 for cid in top if cid in rel)
    return hits / len(top)


def recall_at_k(retrieved_ids: Sequence[str], relevant_ids: Iterable[str], k: int = 5) -> float:
    """Fraction of known relevant chunks found in top-K."""
    rel = set(relevant_ids)
    if not rel:
        return 0.0
    top = set(list(retrieved_ids)[:k])
    return len(top & rel) / len(rel)


def mean_reciprocal_rank(retrieved_ids: Sequence[str], relevant_ids: Iterable[str]) -> float:
    """Reciprocal rank of the first relevant result."""
    rel = set(relevant_ids)
    for rank, cid in enumerate(retrieved_ids, start=1):
        if cid in rel:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_ids: Sequence[str], relevant_ids: Iterable[str], k: int = 5) -> float:
    """Normalized Discounted Cumulative Gain at K with binary relevance."""
    rel = set(relevant_ids)
    if not rel or k <= 0:
        return 0.0
    top = list(retrieved_ids)[:k]
    dcg = sum(
        (1.0 / math.log2(rank + 1)) for rank, cid in enumerate(top, start=1) if cid in rel
    )
    ideal_hits = min(len(rel), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return (dcg / idcg) if idcg > 0 else 0.0
