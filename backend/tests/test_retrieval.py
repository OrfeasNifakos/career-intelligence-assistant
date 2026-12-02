from datetime import UTC, datetime
from uuid import uuid4

from app.domain.models import Document, DocumentKind, EmbeddedChunk
from app.domain.retrieval import reciprocal_rank_fusion
from app.infrastructure.database import to_or_tsquery
from app.services.retrieval import RetrievalService
from tests.fakes import JOB_PROFILE, RESUME_PROFILE, FakeEmbedder, InMemoryRepository


def test_fusion_ranks_items_found_by_both_searches_first() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["c", "d"]])

    # "b" and "d" tie on rank; the sort is stable, so first-seen wins.
    assert [key for key, _ in fused] == ["c", "a", "b", "d"]


def test_fusion_of_a_single_ranking_preserves_its_order() -> None:
    fused = reciprocal_rank_fusion([["x", "y", "z"], []])

    assert [key for key, _ in fused] == ["x", "y", "z"]


def test_fusion_of_nothing_is_empty() -> None:
    assert reciprocal_rank_fusion([[], []]) == []


def test_tsquery_ors_the_terms_and_strips_syntax() -> None:
    assert to_or_tsquery("What skills am I missing?") == "what | skills | am | i | missing"
    assert to_or_tsquery("python & !postgres | (go):*") == "python | postgres | go"
    assert to_or_tsquery("python Python PYTHON") == "python"
    assert to_or_tsquery("?!") == ""


def _repository() -> tuple[InMemoryRepository, Document, Document]:
    repository = InMemoryRepository()
    resume = Document(
        id=uuid4(),
        kind=DocumentKind.RESUME,
        title="Jane",
        filename=None,
        text="",
        profile=RESUME_PROFILE,
        created_at=datetime.now(UTC),
    )
    job = resume.model_copy(
        update={"id": uuid4(), "kind": DocumentKind.JOB, "title": "FDE", "profile": JOB_PROFILE}
    )
    repository.add(
        resume,
        [
            EmbeddedChunk(index=0, section="Overview", text="Jane Doe, Lisbon", embedding=[0.0]),
            EmbeddedChunk(index=1, section="Skills", text="Python and Postgres", embedding=[0.0]),
        ],
    )
    repository.add(
        job,
        [EmbeddedChunk(index=0, section="Requirements", text="Kubernetes", embedding=[0.0])],
    )
    return repository, resume, job


def test_search_promotes_chunks_matched_by_keyword_and_vector() -> None:
    repository, _, _ = _repository()
    service = RetrievalService(FakeEmbedder(), repository)

    results = service.search("python")

    # The vector stand-in ranks "Jane Doe" first; the keyword match lifts "Python" above it.
    assert results[0].text == "Python and Postgres"
    assert results[0].score > results[1].score
    assert len(results) == 3


def test_search_can_be_restricted_to_one_document() -> None:
    repository, _, job = _repository()
    service = RetrievalService(FakeEmbedder(), repository)

    results = service.search("python kubernetes", document_id=job.id)

    assert [chunk.document_id for chunk in results] == [job.id]


def test_search_respects_the_limit() -> None:
    repository, _, _ = _repository()
    service = RetrievalService(FakeEmbedder(), repository)

    assert len(service.search("anything", limit=2)) == 2
