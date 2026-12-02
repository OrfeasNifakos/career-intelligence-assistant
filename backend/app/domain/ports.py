"""Interfaces the use cases depend on. Adapters live in `app.infrastructure`."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from app.domain.models import (
    Document,
    DocumentSummary,
    EmbeddedChunk,
    FitJudgement,
    JobProfile,
    Requirement,
    ResumeProfile,
    RetrievedChunk,
)


class DocumentParser(Protocol):
    def parse(self, filename: str, data: bytes) -> str:
        """Return the plain text of an uploaded file. Raises UnsupportedDocument."""
        ...


class ProfileExtractor(Protocol):
    def extract_resume(self, text: str) -> ResumeProfile: ...

    def extract_job(self, text: str) -> JobProfile: ...


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed passages for storage."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a search query (models may treat queries and passages differently)."""
        ...


class DocumentRepository(Protocol):
    def add(self, document: Document, chunks: list[EmbeddedChunk]) -> None: ...

    def list_summaries(self) -> list[DocumentSummary]: ...

    def get(self, document_id: UUID) -> Document | None: ...

    def delete(self, document_id: UUID) -> bool: ...


class ChunkSearch(Protocol):
    """Two independent rankings; the retrieval service fuses them."""

    def vector_search(
        self, embedding: list[float], limit: int, document_id: UUID | None = None
    ) -> list[RetrievedChunk]: ...

    def keyword_search(
        self, query: str, limit: int, document_id: UUID | None = None
    ) -> list[RetrievedChunk]: ...


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: Any


@dataclass(frozen=True)
class TurnResult:
    """The outcome of one model turn. `content` is replayed to the model unchanged."""

    stop_reason: str | None
    content: list[Any]
    tool_calls: list[ToolCall]
    input_tokens: int
    output_tokens: int


class ChatModel(Protocol):
    def stream_turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Iterator[str | TurnResult]:
        """Yield text deltas as they arrive, then exactly one TurnResult. Raises ChatFailed."""
        ...


@dataclass(frozen=True)
class CandidatePassage:
    ref: str
    section: str
    text: str


@dataclass(frozen=True)
class RequirementCandidates:
    """One job requirement with the resume passages retrieved as possible evidence."""

    index: int
    requirement: Requirement
    passages: list[CandidatePassage]


class FitJudge(Protocol):
    def judge(self, job_title: str, requirements: list[RequirementCandidates]) -> FitJudgement:
        """Assess each requirement against its candidate passages. Raises AssessmentFailed."""
        ...
