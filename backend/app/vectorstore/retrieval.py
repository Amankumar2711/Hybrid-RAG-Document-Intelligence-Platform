"""Authorized dense + BM25 hybrid retrieval with Reciprocal Rank Fusion."""

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from rank_bm25 import BM25Okapi

from app.database.models import DocumentChunk
from app.embeddings.embedding_service import EmbeddingService
from app.vectorstore.client import VectorStoreClient

BM25_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize_bm25(text: str) -> List[str]:
    """Lowercase alphanumeric tokenizer with simple plural normalization."""
    tokens: List[str] = []
    for tok in BM25_TOKEN_RE.findall(text.lower()):
        if len(tok) > 4 and tok.endswith("ies"):
            tokens.append(tok[:-3] + "y")
        elif len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
            tokens.append(tok[:-1])
        else:
            tokens.append(tok)
    return tokens


@dataclass
class RetrievedChunk:
    """A candidate chunk returned by vector, lexical, or hybrid retrieval."""

    chunk_id: str
    document_id: str
    file_name: str
    page: Optional[int]
    section: Optional[str]
    content: str
    score: float
    retrieval_method: str = "vector"


class HybridRetriever:
    """Performs ACL-enforced semantic vector search and optional BM25 RRF fusion."""

    def __init__(self, client: VectorStoreClient, embeddings: EmbeddingService) -> None:
        self.client = client
        self.embeddings = embeddings

    def _dense_search(
        self,
        query: str,
        owner_id: str,
        tenant_id: str,
        authorized_doc_ids: Sequence[str],
        top_k: int,
    ) -> List[RetrievedChunk]:
        if not authorized_doc_ids:
            return []

        collection = self.client.get_collection()
        total_vectors = collection.count()
        if total_vectors == 0:
            return []

        query_vec = self.embeddings.embed_query(query)
        where_filter: dict = {
            "$and": [
                {"owner_id": {"$eq": owner_id}},
                {"tenant_id": {"$eq": tenant_id}},
                {"document_id": {"$in": list(authorized_doc_ids)}},
            ]
        }

        n_results = min(max(top_k, 1), total_vectors)
        results = collection.query(
            query_embeddings=[query_vec],
            n_results=n_results,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        ids = (results.get("ids") or [[]])[0]
        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]

        items: List[RetrievedChunk] = []
        for chunk_id, text, meta, dist in zip(ids, docs, metas, distances):
            page_val = meta.get("page")
            page = int(page_val) if isinstance(page_val, int) and page_val > 0 else None
            section = str(meta.get("section") or "") or None
            similarity = max(0.0, 1.0 - float(dist))
            items.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    document_id=str(meta["document_id"]),
                    file_name=str(meta.get("file_name", "")),
                    page=page,
                    section=section,
                    content=text,
                    score=similarity,
                    retrieval_method="vector",
                )
            )
        return items

    def _bm25_search(
        self,
        query: str,
        authorized_chunks: Sequence[DocumentChunk],
        doc_name_map: Dict[str, str],
        top_k: int,
    ) -> List[RetrievedChunk]:
        if not authorized_chunks:
            return []

        query_tokens = _tokenize_bm25(query)
        if not query_tokens:
            return []

        tokenized_corpus = [_tokenize_bm25(c.content) for c in authorized_chunks]
        if not any(tokenized_corpus):
            return []

        bm25 = BM25Okapi(tokenized_corpus)
        scores = bm25.get_scores(query_tokens)

        ranked_indices = sorted(
            range(len(authorized_chunks)),
            key=lambda idx: scores[idx],
            reverse=True,
        )[:top_k]

        results: List[RetrievedChunk] = []
        for idx in ranked_indices:
            score = float(scores[idx])
            if score <= 0.0:
                continue
            chunk = authorized_chunks[idx]
            results.append(
                RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    file_name=doc_name_map.get(chunk.document_id, ""),
                    page=chunk.page,
                    section=chunk.section,
                    content=chunk.content,
                    score=score,
                    retrieval_method="bm25",
                )
            )
        return results

    @staticmethod
    def reciprocal_rank_fusion(
        dense_results: List[RetrievedChunk],
        bm25_results: List[RetrievedChunk],
        k: int = 60,
        limit: int = 20,
    ) -> List[RetrievedChunk]:
        """Merge dense and lexical rankings using Reciprocal Rank Fusion (RRF)."""
        rrf_scores: Dict[str, float] = {}
        by_id: Dict[str, RetrievedChunk] = {}

        for rank, item in enumerate(dense_results, start=1):
            rrf_scores[item.chunk_id] = rrf_scores.get(item.chunk_id, 0.0) + 1.0 / (k + rank)
            by_id[item.chunk_id] = item

        for rank, item in enumerate(bm25_results, start=1):
            rrf_scores[item.chunk_id] = rrf_scores.get(item.chunk_id, 0.0) + 1.0 / (k + rank)
            if item.chunk_id not in by_id:
                by_id[item.chunk_id] = item

        sorted_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)[:limit]
        merged: List[RetrievedChunk] = []
        for cid in sorted_ids:
            base = by_id[cid]
            merged.append(
                RetrievedChunk(
                    chunk_id=base.chunk_id,
                    document_id=base.document_id,
                    file_name=base.file_name,
                    page=base.page,
                    section=base.section,
                    content=base.content,
                    score=rrf_scores[cid],
                    retrieval_method="hybrid_rrf",
                )
            )
        return merged

    def retrieve(
        self,
        query: str,
        owner_id: str,
        tenant_id: str,
        authorized_doc_ids: Sequence[str],
        authorized_chunks: Sequence[DocumentChunk],
        doc_name_map: Dict[str, str],
        top_k: int = 5,
        use_hybrid: bool = True,
        candidate_pool: int = 20,
    ) -> List[RetrievedChunk]:
        """Retrieve relevant passages strictly scoped to authorized documents."""
        pool_size = max(top_k, candidate_pool) if use_hybrid else top_k
        dense_hits = self._dense_search(
            query=query,
            owner_id=owner_id,
            tenant_id=tenant_id,
            authorized_doc_ids=authorized_doc_ids,
            top_k=pool_size,
        )

        if not use_hybrid:
            return dense_hits[:top_k]

        bm25_hits = self._bm25_search(
            query=query,
            authorized_chunks=authorized_chunks,
            doc_name_map=doc_name_map,
            top_k=pool_size,
        )
        if not bm25_hits:
            return dense_hits[:top_k]

        return self.reciprocal_rank_fusion(
            dense_results=dense_hits,
            bm25_results=bm25_hits,
            limit=pool_size,
        )[:candidate_pool]
