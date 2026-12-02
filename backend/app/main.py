import structlog
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import chat, documents, fit, health
from app.core.config import get_settings
from app.core.logging import configure_logging, request_context_middleware
from app.domain.errors import (
    AssessmentFailed,
    DocumentNotFound,
    DocumentTooLarge,
    DomainError,
    EmptyDocument,
    ExtractionFailed,
    UnsupportedDocument,
    WrongDocumentKind,
)

ERROR_STATUS: dict[type[Exception], int] = {
    UnsupportedDocument: status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    EmptyDocument: status.HTTP_422_UNPROCESSABLE_CONTENT,
    DocumentTooLarge: status.HTTP_413_CONTENT_TOO_LARGE,
    ExtractionFailed: status.HTTP_502_BAD_GATEWAY,
    AssessmentFailed: status.HTTP_502_BAD_GATEWAY,
    DocumentNotFound: status.HTTP_404_NOT_FOUND,
    WrongDocumentKind: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


async def handle_domain_error(request: Request, error: Exception) -> JSONResponse:
    code = ERROR_STATUS.get(type(error), status.HTTP_400_BAD_REQUEST)
    structlog.get_logger("http").warning(
        "domain_error", error=type(error).__name__, detail=str(error), status=code
    )
    return JSONResponse(status_code=code, content={"detail": str(error)})


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="Career Intelligence Assistant API", version="0.1.0")
    app.middleware("http")(request_context_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    app.add_exception_handler(DomainError, handle_domain_error)
    app.include_router(health.router)
    app.include_router(documents.router)
    app.include_router(chat.router)
    app.include_router(fit.router)
    return app


app = create_app()
