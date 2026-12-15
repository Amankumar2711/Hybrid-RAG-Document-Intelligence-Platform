"""Optional CrossEncoder reranker (BAAI/bge-reranker-base)."""

from threading import Lock
from typing import List, Optional

from app.config import Settings
from app.core.logging import get_logger
from app.vectorstore.retrieval import RetrievedChunk

logger = get_logger(__name__)


class CrossEncoderReranker:
    """Reranks retrieved candidate chunks by query-passage relevance."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model = None
        self._lock = Lock()

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import CrossEncoder

                    logger.info("Loading reranker model %s", self.model_name)
                    self._model = CrossEncoder(self.model_name)
        return self._model

    def rerank(
        self,
        query: str,
        candidates: List[RetrievedChunk],
        top_k: int = 5,
    ) -> List[RetrievedChunk]:
        """Score each (query, chunk) pair and return top_k sorted descending."""
        if not candidates:
            return []
        if len(candidates) <= 1:
            return candidates[:top_k]

        model = self._get_model()
        pairs = [(query, c.content) for c in candidates]
        scores = model.predict(pairs)

        scored: List[RetrievedChunk] = []
        for chunk, score in zip(candidates, scores):
            scored.append(
                RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    file_name=chunk.file_name,
                    page=chunk.page,
                    section=chunk.section,
                    content=chunk.content,
                    score=float(score),
                    retrieval_method=f"{chunk.retrieval_method}+rerank",
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]


_reranker_singleton: Optional[CrossEncoderReranker] = None


def get_reranker(settings: Settings) -> CrossEncoderReranker:
    """Return cached CrossEncoder reranker instance."""
    global _reranker_singleton
    if _reranker_singleton is None or _reranker_singleton.model_name != settings.reranker_model_name:
        _reranker_singleton = CrossEncoderReranker(settings.reranker_model_name)
    return _reranker_singleton
