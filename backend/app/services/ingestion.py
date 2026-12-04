"""Use case: turn an uploaded resume or job posting into a stored, searchable document."""

import time
from datetime import UTC, datetime
from pathlib import PurePath
from uuid import uuid4

import structlog

from app.domain.chunking import chunk_text
from app.domain.errors import DocumentTooLarge, EmptyDocument
from app.domain.models import (
    Chunk,
    Document,
    DocumentKind,
    EmbeddedChunk,
    JobProfile,
    Profile,
)
from app.domain.ports import DocumentParser, DocumentRepository, Embedder, ProfileExtractor

log = structlog.get_logger("ingestion")

MIN_DOCUMENT_CHARS = 50
MAX_TITLE_CHARS = 300


def normalise_text(text: str) -> str:
    """Drop NUL bytes (Postgres rejects them) and trailing whitespace on each line."""
    lines = (line.rstrip() for line in text.replace("\x00", "").splitlines())
    return "\n".join(lines).strip()


def _embedding_input(chunk: Chunk) -> str:
    """Prefix the section so a bare bullet still carries its context when embedded."""
    return f"{chunk.section}\n{chunk.text}"


def _default_title(kind: DocumentKind, profile: Profile, filename: str | None) -> str:
    if isinstance(profile, JobProfile) and profile.title:
        organisation = f" at {profile.organisation}" if profile.organisation else ""
        return f"{profile.title}{organisation}"
    if filename:
        return PurePath(filename).stem
    return "Resume" if kind is DocumentKind.RESUME else "Job posting"


class IngestionService:
    def __init__(
        self,
        parser: DocumentParser,
        extractor: ProfileExtractor,
        embedder: Embedder,
        repository: DocumentRepository,
        max_document_chars: int,
    ) -> None:
        self._parser = parser
        self._extractor = extractor
        self._embedder = embedder
        self._repository = repository
        self._max_document_chars = max_document_chars

    def ingest_file(
        self, kind: DocumentKind, filename: str, data: bytes, title: str | None = None
    ) -> Document:
        text = self._parser.parse(filename, data)
        return self._ingest(kind, text, filename=filename, title=title)

    def ingest_text(self, kind: DocumentKind, text: str, title: str | None = None) -> Document:
        return self._ingest(kind, text, filename=None, title=title)

    def _ingest(
        self, kind: DocumentKind, raw_text: str, filename: str | None, title: str | None
    ) -> Document:
        started = time.perf_counter()
        text = normalise_text(raw_text)
        if len(text) < MIN_DOCUMENT_CHARS:
            raise EmptyDocument(
                "No readable text was found. Scanned or image-only files are not supported."
            )
        if len(text) > self._max_document_chars:
            raise DocumentTooLarge(
                f"The document has {len(text)} characters; the limit is {self._max_document_chars}."
            )

        profile: Profile = (
            self._extractor.extract_resume(text)
            if kind is DocumentKind.RESUME
            else self._extractor.extract_job(text)
        )

        document = self.store(kind, text, profile, filename=filename, title=title)

        # Metadata only: document contents are personal data and are never logged.
        log.info(
            "document_ingested",
            document_id=str(document.id),
            kind=kind.value,
            characters=len(text),
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )
        return document

    def store(
        self,
        kind: DocumentKind,
        text: str,
        profile: Profile,
        filename: str | None = None,
        title: str | None = None,
    ) -> Document:
        """Chunk, embed and persist text whose profile is already known.

        `_ingest` calls this after extraction; the eval harness calls it directly to
        index a resume through the real chunking and embedding path without an LLM call.
        """
        chunks = chunk_text(text)
        vectors = self._embedder.embed([_embedding_input(chunk) for chunk in chunks])
        embedded = [
            EmbeddedChunk(**chunk.model_dump(), embedding=vector)
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        document = Document(
            id=uuid4(),
            kind=kind,
            title=(title or _default_title(kind, profile, filename))[:MAX_TITLE_CHARS],
            filename=filename[:MAX_TITLE_CHARS] if filename else None,
            text=text,
            profile=profile,
            created_at=datetime.now(UTC),
        )
        self._repository.add(document, embedded)
        return document
