"""Local embeddings with FastEmbed (ONNX, CPU). No document text leaves the machine."""

from threading import Lock

from fastembed import TextEmbedding

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIMENSIONS = 384
# bge models are trained with this instruction on the query side only.
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class FastEmbedEmbedder:
    """Loads the model on first use: it is a ~130 MB download and slow to initialise."""

    def __init__(self, model_name: str = EMBEDDING_MODEL, cache_dir: str | None = None) -> None:
        self._model_name = model_name
        self._cache_dir = cache_dir
        self._model: TextEmbedding | None = None
        self._lock = Lock()

    def _load(self) -> TextEmbedding:
        with self._lock:
            if self._model is None:
                self._model = TextEmbedding(self._model_name, cache_dir=self._cache_dir)
            return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return [vector.tolist() for vector in self._load().embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return self.embed([QUERY_INSTRUCTION + text])[0]
