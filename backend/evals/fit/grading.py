"""Deterministic grading for fit verdicts. No model calls.

The output space is closed (met, partial, missing), so a verdict is graded by exact match
against the human label. Direction of error matters to a job seeker, so it is tracked
separately: an overclaim tells them they meet something they do not; an underclaim hides
a strength they have.
"""

import math
from collections import Counter
from typing import Any

from app.domain.models import FitStatus

STATUSES: tuple[FitStatus, ...] = ("met", "partial", "missing")
RANK: dict[FitStatus, int] = {"missing": 0, "partial": 1, "met": 2}

METRICS = [
    {"id": "correct", "label": "Correct", "kind": "binary"},
    {"id": "overclaim", "label": "Overclaim", "kind": "binary"},
    {"id": "underclaim", "label": "Underclaim", "kind": "binary"},
]


def grade(expected: FitStatus, predicted: FitStatus) -> dict[str, float]:
    return {
        "correct": float(predicted == expected),
        "overclaim": float(RANK[predicted] > RANK[expected]),
        "underclaim": float(RANK[predicted] < RANK[expected]),
    }


def explain(expected: FitStatus, predicted: FitStatus) -> str:
    if predicted == expected:
        return f"Predicted {predicted}, as labelled."
    direction = "overclaim" if RANK[predicted] > RANK[expected] else "underclaim"
    return f"Predicted {predicted}, labelled {expected} ({direction})."


def wilson_interval(successes: float, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% confidence interval for a proportion; behaves sensibly near 0 and 1."""
    if total == 0:
        return (0.0, 0.0)
    share = successes / total
    denominator = 1 + z**2 / total
    centre = (share + z**2 / (2 * total)) / denominator
    margin = z * math.sqrt(share * (1 - share) / total + z**2 / (4 * total**2)) / denominator
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def _rate(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    total = len(rows)
    hits = sum(row["grade"][metric] for row in rows)
    low, high = wilson_interval(hits, total)
    return {"rate": hits / total if total else 0.0, "n": total, "ci95": [low, high]}


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate scored rows. Everything is recomputed from the per-row grades."""
    expected = Counter(row["expected"] for row in rows)
    confusion = {actual: {guess: 0 for guess in STATUSES} for actual in STATUSES}
    for row in rows:
        confusion[row["expected"]][row["predicted"]] += 1

    per_status = {}
    for status in STATUSES:
        predicted_as = sum(confusion[actual][status] for actual in STATUSES)
        per_status[status] = {
            "recall": confusion[status][status] / expected[status] if expected[status] else None,
            "precision": confusion[status][status] / predicted_as if predicted_as else None,
            "labelled": expected[status],
        }

    with_evidence = [row for row in rows if row["evidence_retrieved"] is not None]
    retrieved = sum(row["evidence_retrieved"] for row in with_evidence)

    return {
        "rows": len(rows),
        "correct": _rate(rows, "correct"),
        "overclaim": _rate(rows, "overclaim"),
        "underclaim": _rate(rows, "underclaim"),
        "majority_baseline": max(expected.values()) / len(rows) if rows else 0.0,
        "confusion": confusion,
        "per_status": per_status,
        "by_difficulty": {
            level: _rate([row for row in rows if row["difficulty"] == level], "correct")
            for level in ("plain", "reworded", "absent")
            if any(row["difficulty"] == level for row in rows)
        },
        # Did hybrid search offer the judge the passage holding the labelled evidence?
        "evidence_retrieved": {
            "rate": retrieved / len(with_evidence) if with_evidence else None,
            "n": len(with_evidence),
        },
    }


def format_summary(summary: dict[str, Any]) -> str:
    def rate(entry: dict[str, Any]) -> str:
        low, high = entry["ci95"]
        interval = f"95% CI {100 * low:.0f} to {100 * high:.0f}"
        return f"{100 * entry['rate']:.1f}% ({interval}, n={entry['n']})"

    lines = [
        f"correct     {rate(summary['correct'])}",
        f"overclaim   {rate(summary['overclaim'])}",
        f"underclaim  {rate(summary['underclaim'])}",
        f"majority-label baseline  {100 * summary['majority_baseline']:.1f}%",
    ]
    for level, entry in summary["by_difficulty"].items():
        lines.append(f"correct on {level:<9} {rate(entry)}")
    evidence = summary["evidence_retrieved"]
    if evidence["rate"] is not None:
        lines.append(
            f"evidence passage retrieved  {100 * evidence['rate']:.1f}% (n={evidence['n']})"
        )
    lines.append("confusion (rows = labelled, columns = predicted: met / partial / missing)")
    for actual in STATUSES:
        counts = "  ".join(f"{summary['confusion'][actual][guess]:>3}" for guess in STATUSES)
        lines.append(f"  {actual:<8} {counts}")
    return "\n".join(lines)
