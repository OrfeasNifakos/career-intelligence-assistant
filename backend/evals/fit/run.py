"""Run the fit-verdict eval.

    uv run python -m evals.fit.run --write-review          # regenerate REVIEW.md
    uv run python -m evals.fit.run --judge oracle --store memory --out <dir>   # wiring check
    uv run python -m evals.fit.run --approve-harness       # record the harness fingerprint
    uv run python -m evals.fit.run --variant baseline      # paid run: Postgres + Claude

Each case indexes its resume through the app's real chunking and embedding, stores the
job with its fixed requirements, and calls the real FitService. Only the judge and the
store can be swapped, for wiring checks that need no database or API key.

Output follows the layout the report builder reads:
    <out>/<variant>/results.jsonl      one row per requirement, written as cases finish
    <out>/<variant>/traces/<id>_rep<k>.json
    <out>/<variant>/errors.jsonl       attempts that produced nothing scorable
"""

import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import anthropic

from app.core.config import get_settings
from app.domain.errors import AssessmentFailed
from app.domain.models import (
    Document,
    DocumentKind,
    FitJudgement,
    FitStatus,
    JobProfile,
    RequirementJudgement,
    ResumeProfile,
)
from app.domain.ports import DocumentRepository, FitJudge, RequirementCandidates
from app.infrastructure.llm_judge import SYSTEM_PROMPT, ClaudeFitJudge, render_requirements
from app.infrastructure.llm_structured import LLMCall
from app.infrastructure.parsers import FileParser
from app.services.fit import FitService
from app.services.ingestion import IngestionService, normalise_text
from app.services.retrieval import RetrievalService
from evals.fit.cases import EVAL_ROOT, FitCase, load_cases, render_review
from evals.fit.grading import METRICS, explain, format_summary, grade, summarise

FLOW = "fit-verdicts"
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / ".claude" / "hillclimb" / FLOW
VARIANT_NAME = re.compile(r"^(baseline|v\d+)$")
JUDGES = ("claude", "oracle", "always-met", "always-missing", "always-fails")
EMPTY_RESUME_PROFILE = ResumeProfile(headline="", skills=[], experience=[], education=[])


# --- Judges -------------------------------------------------------------------------


class RecordingJudge:
    """Passes through to the real judge and keeps what went in and what came out."""

    def __init__(self, inner: FitJudge) -> None:
        self._inner = inner
        self.requirements: list[RequirementCandidates] = []
        self.judgement: FitJudgement | None = None

    def judge(self, job_title: str, requirements: list[RequirementCandidates]) -> FitJudgement:
        self.requirements = requirements
        self.judgement = self._inner.judge(job_title, requirements)
        return self.judgement


class FixedJudge:
    """Wiring-check judge: answers from a fixed list and cites every passage offered."""

    def __init__(self, statuses: Callable[[int], FitStatus]) -> None:
        self._statuses = statuses

    def judge(self, job_title: str, requirements: list[RequirementCandidates]) -> FitJudgement:
        items = []
        for item in requirements:
            status = self._statuses(item.index)
            refs = [] if status == "missing" else [passage.ref for passage in item.passages]
            items.append(
                RequirementJudgement(
                    requirement_index=item.index,
                    status=status,
                    rationale="Fixed answer for a wiring check.",
                    evidence_refs=refs,
                )
            )
        return FitJudgement(summary="Wiring check.", items=items)


class FailingJudge:
    """Wiring-check judge: simulates the LLM provider being unavailable."""

    def judge(self, job_title: str, requirements: list[RequirementCandidates]) -> FitJudgement:
        raise AssessmentFailed("Simulated provider failure")


class _UnusedExtractor:
    def extract_resume(self, text: str) -> ResumeProfile:
        raise AssertionError("The eval never extracts profiles")

    def extract_job(self, text: str) -> JobProfile:
        raise AssertionError("The eval never extracts profiles")


class ModelMismatch(Exception):
    """A different model served the request than the one asked for."""


# --- Backend ------------------------------------------------------------------------


@dataclass
class Backend:
    repository: DocumentRepository
    ingestion: IngestionService
    retrieval: RetrievalService
    make_judge: Callable[[FitCase, list[LLMCall]], FitJudge]
    system_prompt: str


def build_backend(args: argparse.Namespace) -> Backend:
    settings = get_settings()
    repository: Any
    embedder: Any
    if args.store == "memory":
        # Test doubles: no database, no embedding model. For wiring checks only.
        from tests.fakes import FakeEmbedder, InMemoryRepository

        repository, embedder = InMemoryRepository(), FakeEmbedder()
    else:
        from app.api.deps import get_embedder, get_repository

        repository, embedder = get_repository(), get_embedder()

    if args.judge == "claude":
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key or None).with_options(
            timeout=args.timeout_s
        )

        def make_judge(case: FitCase, calls: list[LLMCall]) -> FitJudge:
            return ClaudeFitJudge(client, args.model, args.effort, on_call=calls.append)

        system_prompt = SYSTEM_PROMPT
    else:

        def make_judge(case: FitCase, calls: list[LLMCall]) -> FitJudge:
            if args.judge == "always-fails":
                return FailingJudge()
            if args.judge == "oracle":
                return FixedJudge(lambda index: case.expected[index].status)
            constant: FitStatus = "met" if args.judge == "always-met" else "missing"
            return FixedJudge(lambda index: constant)

        system_prompt = f"(no model call: wiring-check judge '{args.judge}')"

    return Backend(
        repository=repository,
        ingestion=IngestionService(
            FileParser(), _UnusedExtractor(), embedder, repository, settings.max_document_chars
        ),
        retrieval=RetrievalService(embedder, repository),
        make_judge=make_judge,
        system_prompt=system_prompt,
    )


# --- One case -----------------------------------------------------------------------


@dataclass
class Attempt:
    rows: list[dict[str, Any]]
    traces: dict[str, list[dict[str, str]]]


def run_case(case: FitCase, rep: int, backend: Backend, args: argparse.Namespace) -> Attempt:
    """Index the pair, run the real FitService, grade every requirement, clean up."""
    calls: list[LLMCall] = []
    judge = RecordingJudge(backend.make_judge(case, calls))

    # Fresh documents per attempt: nothing is shared between cases or reps.
    resume = backend.ingestion.store(
        DocumentKind.RESUME, normalise_text(case.resume_text), EMPTY_RESUME_PROFILE, title=case.id
    )
    job = Document(
        id=uuid4(),
        kind=DocumentKind.JOB,
        title=case.job.title,
        filename=None,
        text=case.job.title,
        profile=JobProfile(
            title=case.job.title, organisation="", summary="", requirements=case.job.requirements
        ),
        created_at=datetime.now(UTC),
    )
    backend.repository.add(job, [])
    try:
        started = time.perf_counter()
        report = FitService(judge, backend.repository, backend.retrieval).report(job.id, resume.id)
        latency_s = round(time.perf_counter() - started, 3)
    finally:
        backend.repository.delete(job.id)
        backend.repository.delete(resume.id)

    for call in calls:
        if not call.served_model.startswith(call.requested_model):
            raise ModelMismatch(f"asked for {call.requested_model}, served by {call.served_model}")

    usage = {
        field: sum(getattr(call, field) for call in calls)
        for field in (
            "input_tokens",
            "output_tokens",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        )
    }
    model = calls[0].served_model if calls else f"dry-run:{args.judge}"
    raw = {
        item.requirement_index: item for item in (judge.judgement.items if judge.judgement else [])
    }

    rows: list[dict[str, Any]] = []
    traces: dict[str, list[dict[str, str]]] = {}
    for index, (item, expected) in enumerate(zip(report.items, case.expected, strict=True)):
        row_id = case.row_id(index)
        candidates = judge.requirements[index]
        evidence_retrieved = (
            None
            if expected.evidence is None
            else any(expected.evidence in passage.text for passage in candidates.passages)
        )
        raw_verdict = raw.get(index)
        rows.append(
            {
                "prompt_id": row_id,
                "case_id": case.id,
                "rep": rep,
                "prompt": (
                    f"[{item.requirement.priority}] {item.requirement.text}\n"
                    f"Resume: {case.resume_file}"
                ),
                "tags": [expected.difficulty, *case.tags],
                "status": "ok",
                "stop_reason": calls[0].stop_reason if calls else "end_turn",
                "grade": grade(expected.status, item.status),
                "explanation": {"correct": explain(expected.status, item.status)},
                "expected": expected.status,
                "predicted": item.status,
                "difficulty": expected.difficulty,
                "evidence_retrieved": evidence_retrieved,
                "model": model,
                # One model call judges the whole case, so its usage is reported once, on
                # the first row, to keep per-row sums equal to the real spend.
                "usage": usage if index == 0 else dict.fromkeys(usage, 0),
                "latency_s": latency_s,
                "meta": {
                    "raw_status": raw_verdict.status if raw_verdict else None,
                    "downgraded_for_missing_evidence": bool(
                        raw_verdict and raw_verdict.status != item.status
                    ),
                    "passages_offered": len(candidates.passages),
                    "usage_reported_on": case.row_id(0),
                    "latency_scope": "whole case, retrieval and SDK retries included",
                },
            }
        )
        traces[row_id] = [
            {"role": "system", "content": backend.system_prompt},
            {
                "role": "user",
                "content": (
                    "(The real request lists every requirement of the job in one message; "
                    "this is the part for this requirement.)\n\n"
                    + render_requirements(case.job.title, [candidates])
                ),
            },
            {
                "role": "assistant",
                "content": json.dumps(
                    {
                        "model_verdict": raw_verdict.model_dump() if raw_verdict else None,
                        "status_after_evidence_checks": item.status,
                        "rationale_shown_to_user": item.rationale,
                        "labelled": expected.status,
                        "label_note": expected.note,
                    },
                    indent=2,
                ),
            },
        ]
    return Attempt(rows=rows, traces=traces)


def classify_failure(error: BaseException) -> str:
    if isinstance(error, ModelMismatch):
        return "model_mismatch"
    if isinstance(error, AssessmentFailed):
        if isinstance(error.__cause__, anthropic.APITimeoutError):
            return "timeout"
        return "serving_error"
    return "harness_error"


# --- Harness fingerprint ------------------------------------------------------------


def harness_fingerprint() -> str:
    """Hash of the runner, grader and every case file. Changes when any of them change."""
    digest = hashlib.sha256()
    files = sorted(
        path
        for pattern in ("*.py", "cases/*.json", "jobs/*.json", "resumes/*")
        for path in EVAL_ROOT.glob(pattern)
    )
    for path in files:
        digest.update(path.relative_to(EVAL_ROOT).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


# --- Main ---------------------------------------------------------------------------


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--variant", default="baseline", help="'baseline' or 'v<N>'")
    parser.add_argument("--model", default=settings.llm_model)
    parser.add_argument("--effort", default=settings.chat_effort)
    parser.add_argument("--reps", type=int, default=1)
    parser.add_argument("--timeout-s", type=float, default=180.0, help="per model request")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--limit", type=int, help="run only the first N cases (pilot)")
    parser.add_argument("--judge", choices=JUDGES, default="claude")
    parser.add_argument("--store", choices=("postgres", "memory"), default="postgres")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--approve-harness", action="store_true")
    parser.add_argument("--write-review", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cases = load_cases()

    if args.write_review:
        (EVAL_ROOT / "REVIEW.md").write_text(render_review(cases), encoding="utf-8")
        print(f"Wrote {EVAL_ROOT / 'REVIEW.md'}")
        return 0

    if not VARIANT_NAME.match(args.variant):
        print("--variant must be 'baseline' or 'v<N>'", file=sys.stderr)
        return 2

    args.out.mkdir(parents=True, exist_ok=True)
    fingerprint_file = args.out / "harness.sha256"
    if args.approve_harness:
        fingerprint_file.write_text(harness_fingerprint() + "\n", encoding="utf-8")
        print(f"Recorded harness fingerprint in {fingerprint_file}")
        return 0
    if args.judge == "claude":
        approved = fingerprint_file.read_text().strip() if fingerprint_file.exists() else None
        if approved != harness_fingerprint():
            print(
                "The runner, grader or cases changed since they were last approved (or were "
                "never approved). Review them, then run with --approve-harness.",
                file=sys.stderr,
            )
            return 2

    state_file = args.out / "_state.json"
    if not state_file.exists():
        state = {
            "metrics": METRICS,
            "perf_fields": [{"id": "latency_s", "label": "Latency s"}],
        }
        state_file.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    variant_dir = args.out / args.variant
    (variant_dir / "traces").mkdir(parents=True, exist_ok=True)
    results_file, errors_file = variant_dir / "results.jsonl", variant_dir / "errors.jsonl"

    if args.limit:
        cases = cases[: args.limit]
    by_id = {case.id: case for case in cases}
    done = Counter((row["case_id"], row["rep"]) for row in read_jsonl(results_file))
    todo = [
        (case, rep)
        for case in cases
        for rep in range(args.reps)
        if done[(case.id, rep)] != len(case.expected)
    ]
    print(f"{len(cases)} cases x {args.reps} reps: {len(todo)} attempts to run")

    backend = build_backend(args)
    failures = 0
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {
            pool.submit(run_case, case, rep, backend, args): (case, rep) for case, rep in todo
        }
        for future in as_completed(futures):
            case, rep = futures[future]
            try:
                attempt = future.result()
            except Exception as error:  # noqa: BLE001 - every failure is classified and recorded
                failures += 1
                append_jsonl(
                    errors_file,
                    {
                        "case_id": case.id,
                        "rep": rep,
                        "class": classify_failure(error),
                        "error": f"{type(error).__name__}: {error}",
                        "sdk_max_retries": 2,
                        "at": datetime.now(UTC).isoformat(),
                    },
                )
                print(f"  FAILED {case.id} rep{rep}: {classify_failure(error)}: {error}")
                continue
            # Rows are written as each case finishes, so a crash keeps completed work.
            for row in attempt.rows:
                append_jsonl(results_file, row)
            for row_id, turns in attempt.traces.items():
                trace_file = variant_dir / "traces" / f"{row_id}_rep{rep}.json"
                trace_file.write_text(json.dumps(turns, indent=2), encoding="utf-8")
            print(f"  ok {case.id} rep{rep}")

    rows = [
        row
        for row in read_jsonl(results_file)
        if row["case_id"] in by_id and row["rep"] < args.reps
    ]
    if rows:
        summary = summarise(rows)
        (variant_dir / "metrics_summary.json").write_text(
            json.dumps({"args": {k: str(v) for k, v in vars(args).items()}, **summary}, indent=2),
            encoding="utf-8",
        )
        print()
        print(format_summary(summary))
    if failures:
        print(f"\n{failures} attempts failed; see {errors_file}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
