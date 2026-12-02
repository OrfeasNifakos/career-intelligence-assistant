"""Use case: hybrid search over stored chunks."""

from uuid import UUID

from app.domain.models import RetrievedChunk
from app.domain.ports import ChunkSearch, Embedder
from app.domain.retrieval import reciprocal_rank_fusion

CANDIDATES_PER_SEARCH = 20


class RetrievalService:
    def __init__(self, embedder: Embedder, search: ChunkSearch) -> None:
        self._embedder = embedder
        self._search = search

    def search(
        self, query: str, limit: int = 6, document_id: UUID | None = None
    ) -> list[RetrievedChunk]:
        """Semantic and keyword search, fused. Keyword search catches exact terms
        ("Kubernetes", "pgvector") that small embedding models blur together."""
        by_vector = self._search.vector_search(
            self._embedder.embed_query(query), CANDIDATES_PER_SEARCH, document_id
        )
        by_keyword = self._search.keyword_search(query, CANDIDATES_PER_SEARCH, document_id)

        chunks = {chunk.chunk_id: chunk for chunk in [*by_vector, *by_keyword]}
        fused = reciprocal_rank_fusion(
            [[chunk.chunk_id for chunk in by_vector], [chunk.chunk_id for chunk in by_keyword]]
        )
        return [
            chunks[chunk_id].model_copy(update={"score": score})
            for chunk_id, score in fused[:limit]
        ]
