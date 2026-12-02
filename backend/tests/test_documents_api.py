from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_ingestion_service, get_repository
from app.core.config import Settings, get_settings
from app.domain.errors import ExtractionFailed
from app.domain.models import ResumeProfile
from app.infrastructure.parsers import FileParser
from app.main import create_app
from app.services.ingestion import IngestionService
from tests.fakes import FakeEmbedder, FakeExtractor, InMemoryRepository

RESUME_TEXT = (
    "Jane Doe\n\nEXPERIENCE\nAcme, Engineer, 2021 to Present\n- Built a retrieval pipeline."
)


class FailingExtractor(FakeExtractor):
    def extract_resume(self, text: str) -> ResumeProfile:
        raise ExtractionFailed("Could not reach the LLM provider")


def _client(extractor: FakeExtractor, max_upload_bytes: int = 1024) -> TestClient:
    repository = InMemoryRepository()
    service = IngestionService(
        parser=FileParser(),
        extractor=extractor,
        embedder=FakeEmbedder(),
        repository=repository,
        max_document_chars=10_000,
    )
    app = create_app()
    app.dependency_overrides[get_repository] = lambda: repository
    app.dependency_overrides[get_ingestion_service] = lambda: service
    app.dependency_overrides[get_settings] = lambda: Settings(max_upload_bytes=max_upload_bytes)
    return TestClient(app)


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield _client(FakeExtractor())


def test_upload_file_then_list_get_and_delete(client: TestClient) -> None:
    created = client.post(
        "/documents",
        data={"kind": "resume"},
        files={"file": ("jane.txt", RESUME_TEXT.encode(), "text/plain")},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["title"] == "jane"
    assert body["profile"]["skills"] == ["Python", "Postgres"]
    assert "text" not in body

    listed = client.get("/documents").json()
    assert [(item["id"], item["chunk_count"]) for item in listed] == [(body["id"], 2)]

    assert client.get(f"/documents/{body['id']}").json()["kind"] == "resume"
    assert client.delete(f"/documents/{body['id']}").status_code == 204
    assert client.get(f"/documents/{body['id']}").status_code == 404


def test_upload_pasted_job_text(client: TestClient) -> None:
    response = client.post("/documents", data={"kind": "job", "text": RESUME_TEXT})

    assert response.status_code == 201
    assert response.json()["title"] == "Forward Deployed Engineer at Newpage"


def test_exactly_one_of_file_or_text_is_required(client: TestClient) -> None:
    neither = client.post("/documents", data={"kind": "resume"})
    both = client.post(
        "/documents",
        data={"kind": "resume", "text": RESUME_TEXT},
        files={"file": ("jane.txt", b"x", "text/plain")},
    )

    assert neither.status_code == 422
    assert both.status_code == 422


def test_unknown_kind_is_rejected(client: TestClient) -> None:
    response = client.post("/documents", data={"kind": "cover-letter", "text": RESUME_TEXT})

    assert response.status_code == 422


def test_unsupported_file_type_returns_415(client: TestClient) -> None:
    response = client.post(
        "/documents",
        data={"kind": "resume"},
        files={"file": ("resume.exe", b"MZ", "application/octet-stream")},
    )

    assert response.status_code == 415


def test_oversized_upload_returns_413(client: TestClient) -> None:
    response = client.post(
        "/documents",
        data={"kind": "resume"},
        files={"file": ("big.txt", b"a" * 2048, "text/plain")},
    )

    assert response.status_code == 413


def test_empty_document_returns_422(client: TestClient) -> None:
    response = client.post("/documents", data={"kind": "resume", "text": "too short"})

    assert response.status_code == 422


def test_llm_failure_returns_502_and_stores_nothing() -> None:
    client = _client(FailingExtractor())

    response = client.post("/documents", data={"kind": "resume", "text": RESUME_TEXT})

    assert response.status_code == 502
    assert client.get("/documents").json() == []


def test_missing_document_returns_404(client: TestClient) -> None:
    assert client.get(f"/documents/{uuid4()}").status_code == 404
    assert client.delete(f"/documents/{uuid4()}").status_code == 404
