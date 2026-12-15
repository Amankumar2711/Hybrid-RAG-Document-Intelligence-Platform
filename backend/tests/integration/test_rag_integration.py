"""Integration tests for full ingestion -> hybrid retrieval -> grounded RAG -> deletion."""

import asyncio
from pathlib import Path

from app.config import Settings
from app.database.repositories import DocumentRepository, UserRepository
from app.database.session import DatabaseManager
from app.embeddings.embedding_service import EmbeddingService
from app.evaluation.runner import run_evaluation
from app.rag.llm_provider import MockGroundedProvider
from app.rag.pipeline import RagPipeline
from app.vectorstore.client import VectorStoreClient
from app.vectorstore.indexing import VectorIndexer
from app.vectorstore.retrieval import HybridRetriever
from app.workers.ingestion_worker import process_ingestion_job


def test_end_to_end_ingestion_retrieval_and_stale_vector_cleanup(test_settings: Settings):
    db_manager = DatabaseManager(test_settings)
    db_manager.init_db()
    vector_client = VectorStoreClient(test_settings)
    embeddings = EmbeddingService(test_settings)

    test_settings.storage_dir.mkdir(parents=True, exist_ok=True)
    doc_file = test_settings.storage_dir / "sample.md"
    doc_file.write_text(
        "# Refund Policy\nCustomers may request a full refund within 30 days of purchase.\n",
        encoding="utf-8",
    )

    with db_manager.SessionLocal() as db:
        user = UserRepository(db).create("alice", "hashed")
        doc_repo = DocumentRepository(db)
        doc = doc_repo.create(
            owner_id=user.user_id,
            tenant_id=user.tenant_id,
            file_name="refund_policy.md",
            mime_type="text/markdown",
            size_bytes=doc_file.stat().st_size,
            object_key=str(doc_file),
            checksum="abc123",
        )
        job = doc_repo.create_job(doc.document_id)

    process_ingestion_job(doc.document_id, job.job_id, db_manager, vector_client, test_settings)
    assert vector_client.count() >= 1

    with db_manager.SessionLocal() as db:
        doc_repo = DocumentRepository(db)
        updated = doc_repo.get_by_id(doc.document_id)
        assert updated is not None
        assert updated.status == "completed"
        chunks = doc_repo.get_chunks_for_documents([doc.document_id], user.user_id, user.tenant_id)

    retriever = HybridRetriever(vector_client, embeddings)
    pipeline = RagPipeline(test_settings, retriever, MockGroundedProvider())
    result = asyncio.run(
        pipeline.run(
            question="How many days do customers have to request a refund?",
            owner_id=user.user_id,
            tenant_id=user.tenant_id,
            authorized_doc_ids=[doc.document_id],
            authorized_chunks=chunks,
            doc_name_map={doc.document_id: "refund_policy.md"},
        )
    )
    assert result.status == "answered"
    assert "30 days" in result.answer
    assert len(result.sources) >= 1

    # Verify deletion removes all vectors
    VectorIndexer(vector_client, embeddings).delete_document_vectors(doc.document_id)
    assert vector_client.count() == 0


def test_sample_evaluation_benchmark_meets_targets():
    dataset = Path(__file__).resolve().parents[2] / "app" / "evaluation" / "sample_dataset.json"
    report = asyncio.run(run_evaluation(dataset))
    summary = report["summary"]
    assert summary["recall_at_5"] >= 0.85
    assert summary["mrr"] >= 0.70
    assert summary["grounded_answer_rate"] >= 0.90
    assert summary["abstention_accuracy"] >= 0.90
