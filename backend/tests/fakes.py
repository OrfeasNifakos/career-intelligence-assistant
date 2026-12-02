"""In-memory stand-ins for the ports, so tests never touch a network or database."""

from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid5

from app.domain.models import (
    Document,
    DocumentSummary,
    EmbeddedChunk,
    Experience,
    FitJudgement,
    JobProfile,
    Requirement,
    ResumeProfile,
    RetrievedChunk,
)
from app.domain.ports import RequirementCandidates, TurnResult

RESUME_PROFILE = ResumeProfile(
    headline="Backend engineer",
    skills=["Python", "Postgres"],
    experience=[
        Experience(
            title="Engineer",
            organisation="Acme",
            start="2021",
            end="Present",
            highlights=["Built a retrieval pipeline"],
        )
    ],
    education=["BSc Computer Science"],
)

JOB_PROFILE = JobProfile(
    title="Forward Deployed Engineer",
    organisation="Newpage",
    summary="Build AI applications with clients.",
    requirements=[
        Requirement(text="Strong Python", category="skill", priority="must_have"),
        Requirement(text="Healthcare exposure", category="experience", priority="nice_to_have"),
    ],
)


class FakeExtractor:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def extract_resume(self, text: str) -> ResumeProfile:
        self.seen.append(text)
        return RESUME_PROFILE

    def extract_job(self, text: str) -> JobProfile:
        self.seen.append(text)
        return JOB_PROFILE


class FakeEmbedder:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.seen.extend(texts)
        return [[float(len(text)), 0.0, 1.0] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self.embed([text])[0]


class InMemoryRepository:
    def __init__(self) -> None:
        self.documents: dict[UUID, Document] = {}
        self.chunks: dict[UUID, list[EmbeddedChunk]] = {}

    def add(self, document: Document, chunks: list[EmbeddedChunk]) -> None:
        self.documents[document.id] = document
        self.chunks[document.id] = chunks

    def list_summaries(self) -> list[DocumentSummary]:
        return [
            DocumentSummary(
                **document.model_dump(exclude={"text", "profile"}),
                chunk_count=len(self.chunks[document.id]),
            )
            for document in self.documents.values()
        ]

    def get(self, document_id: UUID) -> Document | None:
        return self.documents.get(document_id)

    def delete(self, document_id: UUID) -> bool:
        self.chunks.pop(document_id, None)
        return self.documents.pop(document_id, None) is not None

    # --- ChunkSearch: crude stand-ins that keep the two rankings distinguishable ---

    def _retrieved(self, document_id: UUID | None) -> list[RetrievedChunk]:
        return [
            RetrievedChunk(
                chunk_id=uuid5(doc_id, str(chunk.index)),
                document_id=doc_id,
                document_title=self.documents[doc_id].title,
                kind=self.documents[doc_id].kind,
                section=chunk.section,
                text=chunk.text,
                score=0.0,
            )
            for doc_id, chunks in self.chunks.items()
            if document_id in (None, doc_id)
            for chunk in chunks
        ]

    def vector_search(
        self, embedding: list[float], limit: int, document_id: UUID | None = None
    ) -> list[RetrievedChunk]:
        """Document order: stands in for semantic ranking."""
        return self._retrieved(document_id)[:limit]

    def keyword_search(
        self, query: str, limit: int, document_id: UUID | None = None
    ) -> list[RetrievedChunk]:
        """Chunks containing any query word, most matches first."""
        words = set(query.lower().split())
        scored = [
            (sum(word in chunk.text.lower() for word in words), chunk)
            for chunk in self._retrieved(document_id)
        ]
        ranked = sorted((item for item in scored if item[0]), key=lambda item: -item[0])
        return [chunk for _, chunk in ranked][:limit]


class ScriptedChatModel:
    """Replays prepared turns and records what the service sent to the model."""

    def __init__(self, turns: list[list[str | TurnResult]]) -> None:
        self._turns = list(turns)
        self.calls: list[dict[str, Any]] = []

    def stream_turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Iterator[str | TurnResult]:
        self.calls.append({"system": system, "messages": [*messages], "tools": tools})
        yield from self._turns.pop(0)


class ScriptedFitJudge:
    """Returns a prepared judgement and records what it was asked to judge."""

    def __init__(self, judgement: FitJudgement) -> None:
        self.judgement = judgement
        self.calls: list[list[RequirementCandidates]] = []

    def judge(self, job_title: str, requirements: list[RequirementCandidates]) -> FitJudgement:
        self.calls.append(requirements)
        return self.judgement
