"""The eval harness is code too: check the grader and push known answers through it."""

import json
from pathlib import Path

import pytest

from evals.fit.cases import load_cases, render_review
from evals.fit.grading import grade, summarise, wilson_interval
from evals.fit.run import main


def _run(tmp_path: Path, judge: str, *extra: str) -> dict[str, object]:
    code = main(["--judge", judge, "--store", "memory", "--out", str(tmp_path), *extra])
    assert code == 0
    summary: dict[str, object] = json.loads(
        (tmp_path / "baseline" / "metrics_summary.json").read_text(encoding="utf-8")
    )
    return summary


def test_cases_load_and_every_label_is_consistent() -> None:
    cases = load_cases()

    assert len(cases) >= 3
    assert all(len(case.expected) == len(case.job.requirements) for case in cases)
    assert "| Case | Tags |" in render_review(cases)


def test_grade_separates_direction_of_error() -> None:
    assert grade("met", "met") == {"correct": 1.0, "overclaim": 0.0, "underclaim": 0.0}
    assert grade("missing", "partial") == {"correct": 0.0, "overclaim": 1.0, "underclaim": 0.0}
    assert grade("met", "partial") == {"correct": 0.0, "overclaim": 0.0, "underclaim": 1.0}


def test_wilson_interval_is_bounded_and_contains_the_estimate() -> None:
    low, high = wilson_interval(42, 42)
    assert 0.9 < low < 1.0 and high == 1.0
    low, high = wilson_interval(0, 42)
    assert low == 0.0 and 0.0 < high < 0.1
    assert wilson_interval(0, 0) == (0.0, 0.0)


def test_summary_recomputes_from_rows() -> None:
    rows = [
        {"expected": "met", "predicted": "met", "difficulty": "plain", "evidence_retrieved": True},
        {
            "expected": "met",
            "predicted": "missing",
            "difficulty": "reworded",
            "evidence_retrieved": False,
        },
        {
            "expected": "missing",
            "predicted": "met",
            "difficulty": "absent",
            "evidence_retrieved": None,
        },
    ]
    for row in rows:
        row["grade"] = grade(row["expected"], row["predicted"])  # type: ignore[arg-type]

    summary = summarise(rows)

    assert summary["correct"]["rate"] == pytest.approx(1 / 3)
    assert summary["overclaim"]["rate"] == pytest.approx(1 / 3)
    assert summary["underclaim"]["rate"] == pytest.approx(1 / 3)
    assert summary["confusion"]["met"] == {"met": 1, "partial": 0, "missing": 1}
    assert summary["evidence_retrieved"] == {"rate": 0.5, "n": 2}
    assert summary["per_status"]["met"]["recall"] == 0.5


def test_oracle_answers_score_100_percent_through_the_whole_pipeline(tmp_path: Path) -> None:
    summary = _run(tmp_path, "oracle")

    assert summary["correct"]["rate"] == 1.0  # type: ignore[index]
    rows = (tmp_path / "baseline" / "results.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(rows) == summary["rows"]
    first = json.loads(rows[0])
    assert (tmp_path / "baseline" / "traces" / f"{first['prompt_id']}_rep0.json").exists()
    assert not (tmp_path / "baseline" / "errors.jsonl").exists()


def test_constant_answers_score_no_better_than_the_majority_label(tmp_path: Path) -> None:
    met = _run(tmp_path / "met", "always-met")
    missing = _run(tmp_path / "missing", "always-missing")

    assert met["correct"]["rate"] == pytest.approx(met["majority_baseline"])  # type: ignore[index]
    assert met["underclaim"]["rate"] == 0.0  # type: ignore[index]
    assert missing["correct"]["rate"] < 0.5  # type: ignore[index]
    assert missing["overclaim"]["rate"] == 0.0  # type: ignore[index]


def test_a_finished_run_is_not_repeated_and_reps_add_rows(tmp_path: Path) -> None:
    _run(tmp_path, "oracle")
    results = tmp_path / "baseline" / "results.jsonl"
    once = len(results.read_text(encoding="utf-8").splitlines())

    _run(tmp_path, "oracle")
    assert len(results.read_text(encoding="utf-8").splitlines()) == once

    _run(tmp_path, "oracle", "--reps", "2")
    assert len(results.read_text(encoding="utf-8").splitlines()) == 2 * once


def test_a_paid_run_is_refused_until_the_harness_is_approved(tmp_path: Path) -> None:
    assert main(["--judge", "claude", "--out", str(tmp_path)]) == 2
    assert not (tmp_path / "baseline").exists()


def test_provider_failures_go_to_the_error_file_and_are_never_scored(tmp_path: Path) -> None:
    code = main(["--judge", "always-fails", "--store", "memory", "--out", str(tmp_path)])

    assert code == 1
    errors = (tmp_path / "baseline" / "errors.jsonl").read_text(encoding="utf-8").splitlines()
    assert {json.loads(line)["class"] for line in errors} == {"serving_error"}
    assert not (tmp_path / "baseline" / "results.jsonl").exists()
    assert not (tmp_path / "baseline" / "metrics_summary.json").exists()
