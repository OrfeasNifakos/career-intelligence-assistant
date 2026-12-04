"""Composition root: builds the real adapters. Tests override these providers."""

from functools import lru_cache

import anthropic
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.infrastructure.database import PostgresDocumentRepository
from app.infrastructure.embeddings import FastEmbedEmbedder
from app.infrastructure.llm_chat import ClaudeChatModel
from app.infrastructure.llm_extractor import ClaudeProfileExtractor
from app.infrastructure.llm_judge import ClaudeFitJudge
from app.infrastructure.parsers import FileParser
from app.services.chat import ChatService
from app.services.fit import FitService
from app.services.ingestion import IngestionService
from app.services.retrieval import RetrievalService


@lru_cache
def get_repository() -> PostgresDocumentRepository:
    engine = create_engine(get_settings().database_url, pool_pre_ping=True)
    return PostgresDocumentRepository(sessionmaker(engine))


@lru_cache
def get_llm_client() -> anthropic.Anthropic:
    # With no key configured the SDK falls back to its own credential resolution.
    return anthropic.Anthropic(api_key=get_settings().anthropic_api_key or None)


@lru_cache
def get_embedder() -> FastEmbedEmbedder:
    return FastEmbedEmbedder(cache_dir=get_settings().embedding_cache_dir)


@lru_cache
def get_ingestion_service() -> IngestionService:
    settings = get_settings()
    return IngestionService(
        parser=FileParser(),
        extractor=ClaudeProfileExtractor(get_llm_client(), settings.extraction_model),
        embedder=get_embedder(),
        repository=get_repository(),
        max_document_chars=settings.max_document_chars,
    )


@lru_cache
def get_chat_service() -> ChatService:
    settings = get_settings()
    repository = get_repository()
    return ChatService(
        model=ClaudeChatModel(get_llm_client(), settings.llm_model, settings.chat_effort),
        repository=repository,
        retrieval=RetrievalService(get_embedder(), repository),
        fit=get_fit_service(),
    )


@lru_cache
def get_fit_service() -> FitService:
    settings = get_settings()
    repository = get_repository()
    return FitService(
        judge=ClaudeFitJudge(get_llm_client(), settings.llm_model, settings.chat_effort),
        repository=repository,
        retrieval=RetrievalService(get_embedder(), repository),
    )
