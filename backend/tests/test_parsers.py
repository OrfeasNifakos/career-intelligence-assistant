import io

import pytest
from docx import Document as DocxDocument
from pypdf import PdfWriter

from app.domain.errors import UnsupportedDocument
from app.infrastructure.parsers import FileParser

parser = FileParser()


def _docx_bytes(*paragraphs: str) -> bytes:
    document = DocxDocument()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_parses_plain_text_and_markdown() -> None:
    assert parser.parse("job.txt", b"Senior Engineer") == "Senior Engineer"
    assert parser.parse("job.MD", "# Rôle".encode()) == "# Rôle"


def test_parses_docx_paragraphs() -> None:
    text = parser.parse("resume.docx", _docx_bytes("Jane Doe", "EXPERIENCE"))

    assert text.splitlines() == ["Jane Doe", "EXPERIENCE"]


def test_parses_a_pdf_without_text_as_empty() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)

    assert parser.parse("scan.pdf", buffer.getvalue()).strip() == ""


def test_rejects_unsupported_extensions() -> None:
    with pytest.raises(UnsupportedDocument, match="Unsupported file type"):
        parser.parse("resume.exe", b"MZ")


@pytest.mark.parametrize("filename", ["broken.pdf", "broken.docx"])
def test_rejects_corrupt_files(filename: str) -> None:
    with pytest.raises(UnsupportedDocument, match="Could not read"):
        parser.parse(filename, b"this is not a real document")
