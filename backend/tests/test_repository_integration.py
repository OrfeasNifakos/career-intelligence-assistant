"""Runs against a real Postgres with pgvector. Skipped unless TEST_DATABASE_URL is set.

CI provides the database as a service container; locally:
    docker compose up -d db
    TEST_DATABASE_URL=postgresql+psycopg://career:career@localhost:5432/career uv run pytest
"""

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.domain.models import Document, DocumentKind, EmbeddedChunk
from app.infrastructure.database import PostgresDocumentRepository
from app.infrastructure.embeddings import EMBEDDING_DIMENSIONS
from tests.fakes import RESUME_PROFILE

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(DATABASE_URL is None, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def repository(monkeypatch: pytest.MonkeyPatch) -> Iterator[PostgresDocumentRepository]:
    assert DATABASE_URL is not None
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    get_settings.cache_clear()
    command.upgrade(Config("alembic.ini"), "head")

    engine = create_engine(DATABASE_URL)
    yield PostgresDocumentRepository(sessionmaker(engine))

    with engine.begin() as connection:
        connection.execute(text("TRUNCATE documents CASCADE"))
    engine.dispose()
    get_settings.cache_clear()


def _document() -> Document:
    return Document(
        id=uuid4(),
        kind=DocumentKind.RESUME,
        title="Jane",
        filename="jane.pdf",
        text="Jane Doe",
        profile=RESUME_PROFILE,
        created_at=datetime.now(UTC),
    )


def _chunks(count: int) -> list[EmbeddedChunk]:
    return [
        EmbeddedChunk(
            index=index, section="Skills", text="Python", embedding=[0.1] * EMBEDDING_DIMENSIONS
        )
        for index in range(count)
    ]


def test_round_trips_a_document_with_its_profile(repository: PostgresDocumentRepository) -> None:
    document = _document()

    repository.add(document, _chunks(2))

    assert repository.get(document.id) == document
    assert [(item.id, item.chunk_count) for item in repository.list_summaries()] == [
        (document.id, 2)
    ]


def test_deleting_a_document_removes_its_chunks(repository: PostgresDocumentRepository) -> None:
    document = _document()
    repository.add(document, _chunks(3))

    assert repository.delete(document.id) is True
    assert repository.delete(document.id) is False
    assert repository.get(document.id) is None
    assert repository.list_summaries() == []


def test_vector_search_orders_by_cosine_similarity(repository: PostgresDocumentRepository) -> None:
    document = _document()
    near = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
    far = [0.0, 1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
    repository.add(
        document,
        [
            EmbeddedChunk(index=0, section="Skills", text="far", embedding=far),
            EmbeddedChunk(index=1, section="Skills", text="near", embedding=near),
        ],
    )

    results = repository.vector_search(near, limit=5)

    assert [chunk.text for chunk in results] == ["near", "far"]
    assert results[0].document_title == document.title
    assert repository.vector_search(near, limit=5, document_id=uuid4()) == []


def test_keyword_search_matches_any_term_with_stemming(
    repository: PostgresDocumentRepository,
) -> None:
    document = _document()
    repository.add(
        document,
        [
            EmbeddedChunk(
                index=0,
                section="Experience",
                text="Deployed Kubernetes clusters",
                embedding=[0.1] * EMBEDDING_DIMENSIONS,
            ),
            EmbeddedChunk(
                index=1, section="Education", text="BSc", embedding=[0.1] * EMBEDDING_DIMENSIONS
            ),
        ],
    )

    results = repository.keyword_search("what did I deploy with kubernetes?", limit=5)

    assert [chunk.text for chunk in results] == ["Deployed Kubernetes clusters"]
    assert repository.keyword_search("?!", limit=5) == []
