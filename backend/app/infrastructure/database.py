"""SQLAlchemy tables and the Postgres implementation of DocumentRepository."""

import re
import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Computed, DateTime, ForeignKey, Integer, Select, String, Text, func, select
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

from app.domain.models import (
    Document,
    DocumentKind,
    DocumentSummary,
    EmbeddedChunk,
    JobProfile,
    Profile,
    ResumeProfile,
    RetrievedChunk,
)
from app.infrastructure.embeddings import EMBEDDING_DIMENSIONS


class Base(DeclarativeBase):
    pass


class DocumentRow(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    title: Mapped[str] = mapped_column(String(300))
    filename: Mapped[str | None] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    profile: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChunkRow(Base):
    __tablename__ = "chunks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    # Maintained by Postgres; see migration 0002.
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english', section || ' ' || content)", persisted=True),
    )

    document: Mapped[DocumentRow] = relationship()


def _profile_from_json(kind: str, data: dict[str, Any]) -> Profile:
    if kind == DocumentKind.RESUME:
        return ResumeProfile.model_validate(data)
    return JobProfile.model_validate(data)


MAX_QUERY_TERMS = 32


def to_or_tsquery(query: str) -> str:
    """Build a tsquery that matches any term of a natural-language question.

    Postgres' own helpers AND the terms together, which returns nothing for a question
    like "what skills am I missing for this role". Only word characters are kept, so
    user input can never be parsed as tsquery syntax.
    """
    terms = list(dict.fromkeys(re.findall(r"\w+", query.lower())))
    return " | ".join(terms[:MAX_QUERY_TERMS])


def _to_retrieved(row: ChunkRow, score: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=row.id,
        document_id=row.document_id,
        document_title=row.document.title,
        kind=DocumentKind(row.document.kind),
        section=row.section,
        text=row.content,
        score=score,
    )


class PostgresDocumentRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(self, document: Document, chunks: list[EmbeddedChunk]) -> None:
        """Store the document and its chunks in one transaction."""
        with self._session_factory.begin() as session:
            session.add(
                DocumentRow(
                    id=document.id,
                    kind=document.kind.value,
                    title=document.title,
                    filename=document.filename,
                    content=document.text,
                    profile=document.profile.model_dump(mode="json"),
                    created_at=document.created_at,
                )
            )
            session.flush()
            session.add_all(
                ChunkRow(
                    document_id=document.id,
                    position=chunk.index,
                    section=chunk.section,
                    content=chunk.text,
                    embedding=chunk.embedding,
                )
                for chunk in chunks
            )

    def get(self, document_id: uuid.UUID) -> Document | None:
        with self._session_factory() as session:
            row = session.get(DocumentRow, document_id)
            if row is None:
                return None
            return Document(
                id=row.id,
                kind=DocumentKind(row.kind),
                title=row.title,
                filename=row.filename,
                text=row.content,
                profile=_profile_from_json(row.kind, row.profile),
                created_at=row.created_at,
            )

    def delete(self, document_id: uuid.UUID) -> bool:
        with self._session_factory.begin() as session:
            row = session.get(DocumentRow, document_id)
            if row is None:
                return False
            # Chunks are removed by the database (ON DELETE CASCADE).
            session.delete(row)
            return True

    def _run_search(
        self, statement: Select[ChunkRow, float], limit: int, document_id: uuid.UUID | None
    ) -> list[RetrievedChunk]:
        statement = statement.join(ChunkRow.document).limit(limit)
        if document_id is not None:
            statement = statement.where(ChunkRow.document_id == document_id)
        with self._session_factory() as session:
            return [
                _to_retrieved(row, float(score)) for row, score in session.execute(statement).all()
            ]

    def vector_search(
        self, embedding: list[float], limit: int, document_id: uuid.UUID | None = None
    ) -> list[RetrievedChunk]:
        distance = ChunkRow.embedding.cosine_distance(embedding)
        statement = select(ChunkRow, (1 - distance).label("score")).order_by(distance)
        return self._run_search(statement, limit, document_id)

    def keyword_search(
        self, query: str, limit: int, document_id: uuid.UUID | None = None
    ) -> list[RetrievedChunk]:
        terms = to_or_tsquery(query)
        if not terms:
            return []
        tsquery = func.to_tsquery("english", terms)
        rank = func.ts_rank_cd(ChunkRow.search_vector, tsquery)
        statement = (
            select(ChunkRow, rank.label("score"))
            .where(ChunkRow.search_vector.op("@@")(tsquery))
            .order_by(rank.desc())
        )
        return self._run_search(statement, limit, document_id)

    def list_summaries(self) -> list[DocumentSummary]:
        chunk_count = func.count(ChunkRow.id)
        statement = (
            select(DocumentRow, chunk_count)
            .outerjoin(ChunkRow, ChunkRow.document_id == DocumentRow.id)
            .group_by(DocumentRow.id)
            .order_by(DocumentRow.created_at)
        )
        with self._session_factory() as session:
            return [
                DocumentSummary(
                    id=row.id,
                    kind=DocumentKind(row.kind),
                    title=row.title,
                    filename=row.filename,
                    chunk_count=count,
                    created_at=row.created_at,
                )
                for row, count in session.execute(statement).all()
            ]
