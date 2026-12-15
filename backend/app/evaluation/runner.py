"""Curated benchmark dataset and repeatable evaluation runner."""

import asyncio
import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from app.config import Settings
from app.database.session import DatabaseManager
from app.embeddings.embedding_service import EmbeddingService
from app.evaluation.metrics import mean_reciprocal_rank, ndcg_at_k, precision_at_k, recall_at_k
from app.ingestion.extraction import extract_document
from app.processing.chunker import build_chunks
from app.processing.cleaner import clean_segments
from app.rag.llm_provider import MockGroundedProvider
from app.rag.pipeline import RagPipeline
from app.vectorstore.client import VectorStoreClient
from app.vectorstore.indexing import VectorIndexer
from app.vectorstore.retrieval import HybridRetriever


def load_eval_dataset(dataset_path: Path) -> Dict[str, Any]:
    """Load curated evaluation corpus and labelled questions."""
    return json.loads(dataset_path.read_text(encoding="utf-8"))


async def run_evaluation(dataset_path: Path) -> Dict[str, Any]:
    """Index the benchmark corpus into a temporary store and compute Section 1.5 / 11 metrics."""
    data = load_eval_dataset(dataset_path)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        settings = Settings(
            database_url=f"sqlite:///{(tmp_path / 'eval.db').as_posix()}",
            chroma_persist_dir=tmp_path / "chroma",
            embedding_provider="hash",
            llm_provider="mock",
            hybrid_search_enabled=True,
        )
        db_manager = DatabaseManager(settings)
        db_manager.init_db()
        vector_client = VectorStoreClient(settings)
        try:
            return await _execute_eval_run(data, tmp_path, settings, db_manager, vector_client)
        finally:
            vector_client.close()
            db_manager.engine.dispose()


async def _execute_eval_run(
    data: Dict[str, Any],
    tmp_path: Path,
    settings: Settings,
    db_manager: DatabaseManager,
    vector_client: VectorStoreClient,
) -> Dict[str, Any]:
        embeddings = EmbeddingService(settings)
        indexer = VectorIndexer(vector_client, embeddings)
        retriever = HybridRetriever(vector_client, embeddings)
        pipeline = RagPipeline(settings, retriever, MockGroundedProvider())

        from app.database.models import DocumentChunk
        from app.database.repositories import DocumentRepository, UserRepository

        with db_manager.SessionLocal() as db:
            user_repo = UserRepository(db)
            doc_repo = DocumentRepository(db)
            user = user_repo.create("eval_user", "hashed")

            doc_ids: List[str] = []
            doc_name_map: Dict[str, str] = {}
            all_db_chunks: List[DocumentChunk] = []

            for doc_spec in data["documents"]:
                doc_file = tmp_path / doc_spec["file_name"]
                doc_file.write_text(doc_spec["content"], encoding="utf-8")
                doc = doc_repo.create(
                    owner_id=user.user_id,
                    tenant_id=user.tenant_id,
                    file_name=doc_spec["file_name"],
                    mime_type="text/markdown",
                    size_bytes=doc_file.stat().st_size,
                    object_key=str(doc_file),
                    checksum=doc_spec["id"],
                    document_id=doc_spec["id"],
                )
                extraction = extract_document(doc_file)
                cleaned = clean_segments(extraction.segments)
                chunks = build_chunks(
                    segments=cleaned,
                    document_id=doc.document_id,
                    owner_id=user.user_id,
                    tenant_id=user.tenant_id,
                    file_name=doc.file_name,
                    chunk_size=settings.chunk_size,
                    chunk_overlap=settings.chunk_overlap,
                )
                indexer.index_chunks(chunks)
                db_chunks = [
                    DocumentChunk(
                        chunk_id=c.chunk_id,
                        document_id=c.document_id,
                        owner_id=c.owner_id,
                        tenant_id=c.tenant_id,
                        page=c.page,
                        section=c.section,
                        chunk_index=c.chunk_index,
                        content=c.content,
                        char_count=len(c.content),
                    )
                    for c in chunks
                ]
                doc_repo.replace_chunks(doc.document_id, db_chunks)
                doc_repo.update_document_status(doc.document_id, "completed", len(cleaned), len(chunks))
                doc_ids.append(doc.document_id)
                doc_name_map[doc.document_id] = doc.file_name
                all_db_chunks.extend(db_chunks)

        recall_scores: List[float] = []
        precision_scores: List[float] = []
        mrr_scores: List[float] = []
        ndcg_scores: List[float] = []
        answerable_hits = 0
        answerable_total = 0
        abstention_hits = 0
        abstention_total = 0
        latencies: List[float] = []
        case_results: List[Dict[str, Any]] = []

        for q in data["questions"]:
            expected_keywords = [kw.lower() for kw in q.get("expected_keywords", [])]
            is_answerable = bool(q.get("answerable", True))

            # Identify ground-truth relevant chunks by expected document and keyword match
            relevant_chunk_ids = [
                c.chunk_id
                for c in all_db_chunks
                if c.document_id in q.get("expected_doc_ids", [])
                and any(kw in c.content.lower() for kw in expected_keywords)
            ]

            retrieved = retriever.retrieve(
                query=q["question"],
                owner_id=user.user_id,
                tenant_id=user.tenant_id,
                authorized_doc_ids=doc_ids,
                authorized_chunks=all_db_chunks,
                doc_name_map=doc_name_map,
                top_k=5,
                use_hybrid=True,
            )
            retrieved_ids = [r.chunk_id for r in retrieved]

            if is_answerable and relevant_chunk_ids:
                recall_scores.append(recall_at_k(retrieved_ids, relevant_chunk_ids, k=5))
                precision_scores.append(precision_at_k(retrieved_ids, relevant_chunk_ids, k=5))
                mrr_scores.append(mean_reciprocal_rank(retrieved_ids, relevant_chunk_ids))
                ndcg_scores.append(ndcg_at_k(retrieved_ids, relevant_chunk_ids, k=5))

            rag_res = await pipeline.run(
                question=q["question"],
                owner_id=user.user_id,
                tenant_id=user.tenant_id,
                authorized_doc_ids=doc_ids,
                authorized_chunks=all_db_chunks,
                doc_name_map=doc_name_map,
            )
            latencies.append(rag_res.latency_ms)

            if is_answerable:
                answerable_total += 1
                if rag_res.status == "answered" and rag_res.sources:
                    answerable_hits += 1
            else:
                abstention_total += 1
                if rag_res.status == "insufficient_evidence":
                    abstention_hits += 1

            case_results.append(
                {
                    "id": q["id"],
                    "answerable": is_answerable,
                    "status": rag_res.status,
                    "sources_count": len(rag_res.sources),
                    "latency_ms": rag_res.latency_ms,
                }
            )

        def avg(vals: List[float]) -> float:
            return round(sum(vals) / len(vals), 4) if vals else 0.0

        return {
            "summary": {
                "recall_at_5": avg(recall_scores),
                "precision_at_5": avg(precision_scores),
                "mrr": avg(mrr_scores),
                "ndcg_at_5": avg(ndcg_scores),
                "grounded_answer_rate": round(answerable_hits / max(answerable_total, 1), 4),
                "abstention_accuracy": round(abstention_hits / max(abstention_total, 1), 4),
                "avg_latency_ms": avg(latencies),
                "total_questions": len(data["questions"]),
            },
            "cases": case_results,
        }


if __name__ == "__main__":
    default_dataset = Path(__file__).resolve().parent / "sample_dataset.json"
    report = asyncio.run(run_evaluation(default_dataset))
    print(json.dumps(report, indent=2))
