import pytest

from app.domain.errors import DocumentTooLarge, EmptyDocument
from app.domain.models import DocumentKind
from app.infrastructure.parsers import FileParser
from app.services.ingestion import IngestionService
from tests.fakes import JOB_PROFILE, RESUME_PROFILE, FakeEmbedder, FakeExtractor, InMemoryRepository

RESUME_TEXT = """Jane Doe

EXPERIENCE
Acme, Engineer, 2021 to Present
- Built a retrieval pipeline used by forty analysts.

SKILLS
Python, Postgres
"""


class Harness:
    def __init__(self, max_document_chars: int = 10_000) -> None:
        self.extractor = FakeExtractor()
        self.embedder = FakeEmbedder()
        self.repository = InMemoryRepository()
        self.service = IngestionService(
            parser=FileParser(),
            extractor=self.extractor,
            embedder=self.embedder,
            repository=self.repository,
            max_document_chars=max_document_chars,
        )


def test_ingesting_a_resume_stores_profile_and_embedded_chunks() -> None:
    harness = Harness()

    document = harness.service.ingest_file(DocumentKind.RESUME, "jane.txt", RESUME_TEXT.encode())

    assert document.profile == RESUME_PROFILE
    assert harness.repository.get(document.id) == document
    stored = harness.repository.chunks[document.id]
    assert [chunk.section for chunk in stored] == ["Overview", "EXPERIENCE", "SKILLS"]
    assert all(chunk.embedding for chunk in stored)


def test_chunks_are_embedded_with_their_section_as_context() -> None:
    harness = Harness()

    harness.service.ingest_text(DocumentKind.RESUME, RESUME_TEXT)

    assert harness.embedder.seen[2] == "SKILLS\nPython, Postgres"


def test_resume_title_defaults_to_the_file_name() -> None:
    harness = Harness()

    document = harness.service.ingest_file(
        DocumentKind.RESUME, "jane-doe.txt", RESUME_TEXT.encode()
    )

    assert document.title == "jane-doe"


def test_job_title_defaults_to_the_extracted_role_and_organisation() -> None:
    harness = Harness()

    document = harness.service.ingest_text(DocumentKind.JOB, RESUME_TEXT)

    assert document.profile == JOB_PROFILE
    assert document.title == "Forward Deployed Engineer at Newpage"


def test_an_explicit_title_wins() -> None:
    harness = Harness()

    document = harness.service.ingest_text(DocumentKind.JOB, RESUME_TEXT, title="Job #2")

    assert document.title == "Job #2"


def test_documents_without_readable_text_are_rejected_before_any_llm_call() -> None:
    harness = Harness()

    with pytest.raises(EmptyDocument):
        harness.service.ingest_text(DocumentKind.RESUME, "   \n  ")

    assert harness.extractor.seen == []
    assert harness.repository.documents == {}


def test_over_long_documents_are_rejected_before_any_llm_call() -> None:
    harness = Harness(max_document_chars=100)

    with pytest.raises(DocumentTooLarge):
        harness.service.ingest_text(DocumentKind.RESUME, "word " * 100)

    assert harness.extractor.seen == []


def test_nul_bytes_are_stripped_before_storage() -> None:
    harness = Harness()

    document = harness.service.ingest_text(
        DocumentKind.RESUME, RESUME_TEXT.replace("Jane", "Ja\x00ne")
    )

    assert "\x00" not in document.text
    assert document.text.startswith("Jane Doe")
