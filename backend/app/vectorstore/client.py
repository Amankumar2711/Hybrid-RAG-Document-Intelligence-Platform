"""ChromaDB persistent client wrapper."""

from pathlib import Path
from threading import Lock
from typing import Optional

import chromadb
from chromadb.api.models.Collection import Collection

from app.config import Settings


class VectorStoreClient:
    """Manages persistent ChromaDB collection access."""

    def __init__(self, settings: Settings) -> None:
        self.persist_dir = Path(settings.chroma_persist_dir)
        self.collection_name = settings.chroma_collection_name
        self._client = None
        self._collection: Optional[Collection] = None
        self._lock = Lock()

    def get_collection(self) -> Collection:
        if self._collection is None:
            with self._lock:
                if self._collection is None:
                    self.persist_dir.mkdir(parents=True, exist_ok=True)
                    self._client = chromadb.PersistentClient(path=str(self.persist_dir))
                    self._collection = self._client.get_or_create_collection(
                        name=self.collection_name,
                        metadata={"hnsw:space": "cosine"},
                    )
        return self._collection

    def count(self) -> int:
        return self.get_collection().count()

    def close(self) -> None:
        """Release underlying ChromaDB client resources."""
        with self._lock:
            if self._client is not None:
                system = getattr(self._client, "_system", None)
                if system is not None and hasattr(system, "stop"):
                    try:
                        system.stop()
                    except Exception:
                        pass
            self._collection = None
            self._client = None
