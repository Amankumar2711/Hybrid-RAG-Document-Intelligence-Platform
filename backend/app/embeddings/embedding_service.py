"""Embedding service supporting SentenceTransformers (BGE/E5) and deterministic hash fallback."""

import hashlib
import math
import re
from threading import Lock
from typing import List, Optional

from app.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "
TOKEN_RE = re.compile(r"[a-z0-9]+")


class EmbeddingService:
    """Thread-safe wrapper around document and query embeddings."""

    def __init__(self, settings: Settings) -> None:
        self.provider = settings.embedding_provider.lower()
        self.model_name = settings.embedding_model_name
        self.dimensions = settings.embedding_dimensions
        self._model = None
        self._lock = Lock()

    def _get_st_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    logger.info("Loading embedding model %s", self.model_name)
                    self._model = SentenceTransformer(self.model_name)
        return self._model

    def _hash_embed(self, text: str) -> List[float]:
        """Deterministic L2-normalized bag-of-ngrams embedding for offline tests/CI."""
        vec = [0.0] * self.dimensions
        tokens = TOKEN_RE.findall(text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec

        features = list(tokens)
        features.extend(f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1))
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            val = int.from_bytes(digest, "little")
            idx = val % self.dimensions
            sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def _format_document(self, text: str) -> str:
        if "e5" in self.model_name.lower():
            return f"passage: {text}"
        return text

    def _format_query(self, text: str) -> str:
        lower = self.model_name.lower()
        if "bge" in lower and "m3" not in lower:
            return f"{BGE_QUERY_INSTRUCTION}{text}"
        if "e5" in lower:
            return f"query: {text}"
        return text

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Embed a batch of document chunks."""
        if not texts:
            return []
        if self.provider == "hash":
            return [self._hash_embed(t) for t in texts]

        model = self._get_st_model()
        formatted = [self._format_document(t) for t in texts]
        vectors = model.encode(formatted, normalize_embeddings=True, show_progress_bar=False)
        return [vec.tolist() for vec in vectors]

    def embed_query(self, query: str) -> List[float]:
        """Embed a single user query using model-compatible formatting."""
        if self.provider == "hash":
            return self._hash_embed(query)

        model = self._get_st_model()
        formatted = self._format_query(query)
        vector = model.encode([formatted], normalize_embeddings=True, show_progress_bar=False)[0]
        return vector.tolist()


_embedding_service_singleton: Optional[EmbeddingService] = None


def get_embedding_service(settings: Settings) -> EmbeddingService:
    """Return cached embedding service instance."""
    global _embedding_service_singleton
    if (
        _embedding_service_singleton is None
        or _embedding_service_singleton.provider != settings.embedding_provider.lower()
        or _embedding_service_singleton.model_name != settings.embedding_model_name
    ):
        _embedding_service_singleton = EmbeddingService(settings)
    return _embedding_service_singleton
