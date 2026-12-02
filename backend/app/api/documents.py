from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel

from app.api.deps import get_ingestion_service, get_repository
from app.core.config import Settings, get_settings
from app.domain.errors import DocumentTooLarge
from app.domain.models import Document, DocumentKind, DocumentSummary, Profile
from app.domain.ports import DocumentRepository
from app.services.ingestion import IngestionService

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentDetail(BaseModel):
    id: UUID
    kind: DocumentKind
    title: str
    filename: str | None
    profile: Profile
    created_at: datetime

    @classmethod
    def from_document(cls, document: Document) -> "DocumentDetail":
        return cls(**document.model_dump(exclude={"text"}))


@router.post("", response_model=DocumentDetail, status_code=status.HTTP_201_CREATED)
def upload_document(
    kind: Annotated[DocumentKind, Form()],
    service: Annotated[IngestionService, Depends(get_ingestion_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[UploadFile | None, File()] = None,
    text: Annotated[str | None, Form()] = None,
    title: Annotated[str | None, Form(max_length=300)] = None,
) -> DocumentDetail:
    """Ingest a resume or job posting, sent either as a file or as pasted text."""
    if (file is None) == (text is None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Provide exactly one of 'file' or 'text'."
        )

    if file is not None:
        # Read one byte past the limit so an oversized upload is detected without
        # loading all of it into memory.
        data = file.file.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            raise DocumentTooLarge(f"Files are limited to {settings.max_upload_bytes} bytes.")
        document = service.ingest_file(kind, file.filename or "upload", data, title)
    else:
        document = service.ingest_text(kind, text or "", title)
    return DocumentDetail.from_document(document)


@router.get("", response_model=list[DocumentSummary])
def list_documents(
    repository: Annotated[DocumentRepository, Depends(get_repository)],
) -> list[DocumentSummary]:
    return repository.list_summaries()


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(
    document_id: UUID,
    repository: Annotated[DocumentRepository, Depends(get_repository)],
) -> DocumentDetail:
    document = repository.get(document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    return DocumentDetail.from_document(document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    repository: Annotated[DocumentRepository, Depends(get_repository)],
) -> Response:
    if not repository.delete(document_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
