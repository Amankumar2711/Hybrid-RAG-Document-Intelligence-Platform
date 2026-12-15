"""Vector indexing and deletion operations ensuring zero stale vectors."""

from typing import List

from app.embeddings.embedding_service import EmbeddingService
from app.processing.chunker import ChunkRecord
from app.vectorstore.client import VectorStoreClient


class VectorIndexer:
    """Handles embedding and upserting/deleting document chunks in ChromaDB."""

    def __init__(self, client: VectorStoreClient, embeddings: EmbeddingService) -> None:
        self.client = client
        self.embeddings = embeddings

    def index_chunks(self, chunks: List[ChunkRecord], batch_size: int = 64) -> int:
        """Embed and upsert chunks with ACL and provenance metadata."""
        if not chunks:
            return 0

        collection = self.client.get_collection()
        total = 0
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            texts = [c.content for c in batch]
            vectors = self.embeddings.embed_documents(texts)
            metadatas = [
                {
                    "document_id": c.document_id,
                    "owner_id": c.owner_id,
                    "tenant_id": c.tenant_id,
                    "file_name": c.file_name,
                    "page": c.page if c.page is not None else -1,
                    "section": c.section or "",
                    "chunk_index": c.chunk_index,
                }
                for c in batch
            ]
            collection.upsert(
                ids=[c.chunk_id for c in batch],
                embeddings=vectors,
                documents=texts,
                metadatas=metadatas,
            )
            total += len(batch)
        return total

    def delete_document_vectors(self, document_id: str) -> None:
        """Remove all vector entries associated with a document ID."""
        collection = self.client.get_collection()
        collection.delete(where={"document_id": document_id})
