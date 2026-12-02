"""Turn uploaded files into plain text. Dispatches on file extension."""

import io
from pathlib import PurePath
from zipfile import BadZipFile

from docx import Document as DocxDocument
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.domain.errors import UnsupportedDocument

TEXT_EXTENSIONS = {".txt", ".md"}
SUPPORTED_EXTENSIONS = {".pdf", ".docx", *TEXT_EXTENSIONS}


def _parse_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join(page.extract_text() or "" for page in reader.pages)


def _parse_docx(data: bytes) -> str:
    document = DocxDocument(io.BytesIO(data))
    lines = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(lines)


def _parse_text(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


class FileParser:
    def parse(self, filename: str, data: bytes) -> str:
        extension = PurePath(filename).suffix.lower()
        try:
            if extension == ".pdf":
                return _parse_pdf(data)
            if extension == ".docx":
                return _parse_docx(data)
            if extension in TEXT_EXTENSIONS:
                return _parse_text(data)
        except (PyPdfError, BadZipFile, ValueError, KeyError, OSError) as error:
            raise UnsupportedDocument(f"Could not read '{filename}' as {extension}") from error
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise UnsupportedDocument(f"Unsupported file type '{extension}'. Supported: {supported}")
