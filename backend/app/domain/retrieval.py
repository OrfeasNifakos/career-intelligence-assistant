"""Rank fusion for hybrid search."""

from collections.abc import Hashable, Sequence

RRF_K = 60  # Standard constant: dampens the gap between adjacent ranks.


def reciprocal_rank_fusion[KeyT: Hashable](
    rankings: Sequence[Sequence[KeyT]], k: int = RRF_K
) -> list[tuple[KeyT, float]]:
    """Merge ranked lists by position, not by score.

    Vector distances and keyword ranks are on unrelated scales, so each item scores
    1 / (k + rank) per list it appears in. Items found by both searches rise to the top.
    """
    scores: dict[KeyT, float] = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)
