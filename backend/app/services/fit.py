"""Use case: the fit matrix. Each job requirement is judged against resume evidence.

Retrieval narrows the resume to a few candidate passages per requirement; the LLM judges
each requirement from those passages only; code then enforces that every positive
verdict quotes a real passage and computes the score. The LLM never produces the score.
"""

import time
from uuid import UUID

import structlog

from app.domain.errors import DocumentNotFound, WrongDocumentKind
from app.domain.models import (
    Document,
    DocumentKind,
    Evidence,
    FitJudgement,
    FitReport,
    FitStatus,
    JobProfile,
    RequirementFit,
)
from app.domain.ports import (
    CandidatePassage,
    DocumentRepository,
    FitJudge,
    RequirementCandidates,
)
from app.services.retrieval import RetrievalService

log = structlog.get_logger("fit")

PASSAGES_PER_REQUIREMENT = 3
MAX_CACHED_REPORTS = 64

STATUS_CREDIT: dict[FitStatus, float] = {"met": 1.0, "partial": 0.5, "missing": 0.0}
PRIORITY_WEIGHT = {"must_have": 2.0, "nice_to_have": 1.0}

NO_EVIDENCE = "No supporting passage was found in the resume."
NOT_ASSESSED = "This requirement was not assessed."


def fit_score(items: list[RequirementFit]) -> int:
    """Weighted share of requirements covered. Must-haves count double."""
    total = sum(PRIORITY_WEIGHT[item.requirement.priority] for item in items)
    if total == 0:
        return 0
    earned = sum(
        PRIORITY_WEIGHT[item.requirement.priority] * STATUS_CREDIT[item.status] for item in items
    )
    return round(100 * earned / total)


class FitService:
    def __init__(
        self, judge: FitJudge, repository: DocumentRepository, retrieval: RetrievalService
    ) -> None:
        self._judge = judge
        self._repository = repository
        self._retrieval = retrieval
        # Documents are immutable once stored, so a report for a pair never goes stale.
        # In-process only: a restart or a second instance recomputes.
        self._cache: dict[tuple[UUID, UUID], FitReport] = {}

    def report(self, job_id: UUID, resume_id: UUID | None = None) -> FitReport:
        job = self._load(job_id, DocumentKind.JOB)
        resume = self._load(resume_id or self._latest_resume_id(), DocumentKind.RESUME)

        cached = self._cache.get((job.id, resume.id))
        if cached is not None:
            return cached

        started = time.perf_counter()
        if not isinstance(job.profile, JobProfile):
            raise WrongDocumentKind(f"'{job.title}' has no job profile.")
        candidates, passages = self._gather_candidates(job.profile, resume.id)

        if candidates:
            judgement = self._judge.judge(job.title, candidates)
        else:
            judgement = FitJudgement(
                summary="No requirements were found in this posting.", items=[]
            )

        items = self._reconcile(candidates, judgement, passages)
        report = FitReport(
            job_id=job.id,
            job_title=job.title,
            resume_id=resume.id,
            resume_title=resume.title,
            score=fit_score(items),
            summary=judgement.summary,
            items=items,
        )

        if len(self._cache) >= MAX_CACHED_REPORTS:
            self._cache.pop(next(iter(self._cache)))
        self._cache[(job.id, resume.id)] = report

        log.info(
            "fit_report_built",
            job_id=str(job.id),
            resume_id=str(resume.id),
            requirements=len(items),
            score=report.score,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )
        return report

    def _load(self, document_id: UUID, kind: DocumentKind) -> Document:
        document = self._repository.get(document_id)
        if document is None:
            raise DocumentNotFound(f"No document with id {document_id}.")
        if document.kind is not kind:
            raise WrongDocumentKind(f"'{document.title}' is not a {kind.value}.")
        return document

    def _latest_resume_id(self) -> UUID:
        resumes = [
            summary
            for summary in self._repository.list_summaries()
            if summary.kind is DocumentKind.RESUME
        ]
        if not resumes:
            raise DocumentNotFound("Upload a resume first.")
        return max(resumes, key=lambda summary: summary.created_at).id

    def _gather_candidates(
        self, job: JobProfile, resume_id: UUID
    ) -> tuple[list[RequirementCandidates], dict[str, Evidence]]:
        """Retrieve resume passages per requirement. A passage has one ref across the report."""
        refs: dict[UUID, str] = {}
        passages: dict[str, Evidence] = {}
        candidates: list[RequirementCandidates] = []
        for index, requirement in enumerate(job.requirements):
            found: list[CandidatePassage] = []
            chunks = self._retrieval.search(
                requirement.text, limit=PASSAGES_PER_REQUIREMENT, document_id=resume_id
            )
            for chunk in chunks:
                ref = refs.setdefault(chunk.chunk_id, f"E{len(refs) + 1}")
                passages[ref] = Evidence(section=chunk.section, text=chunk.text)
                found.append(CandidatePassage(ref=ref, section=chunk.section, text=chunk.text))
            candidates.append(RequirementCandidates(index, requirement, found))
        return candidates, passages

    @staticmethod
    def _reconcile(
        candidates: list[RequirementCandidates],
        judgement: FitJudgement,
        passages: dict[str, Evidence],
    ) -> list[RequirementFit]:
        """Trust the LLM's verdicts only as far as they can be checked.

        - A requirement the LLM skipped is reported as missing, not silently dropped.
        - Evidence must be a passage that was actually offered for that requirement.
        - "met" or "partial" with no valid evidence is downgraded to "missing".
        """
        verdicts = {item.requirement_index: item for item in judgement.items}
        items: list[RequirementFit] = []
        for candidate in candidates:
            verdict = verdicts.get(candidate.index)
            if verdict is None:
                items.append(
                    RequirementFit(
                        requirement=candidate.requirement,
                        status="missing",
                        rationale=NOT_ASSESSED,
                        evidence=[],
                    )
                )
                continue

            offered = {passage.ref for passage in candidate.passages}
            valid_refs = [ref for ref in dict.fromkeys(verdict.evidence_refs) if ref in offered]
            status, rationale = verdict.status, verdict.rationale
            if status != "missing" and not valid_refs:
                status, rationale = "missing", NO_EVIDENCE
            items.append(
                RequirementFit(
                    requirement=candidate.requirement,
                    status=status,
                    rationale=rationale,
                    evidence=[passages[ref] for ref in valid_refs] if status != "missing" else [],
                )
            )
        return items
