"""Asynchronous document ingestion pipeline with retries and cross-store consistency."""

import time
from datetime import datetime, timezone
from pathlib import Path

from app.config import Settings
from app.core.logging import get_logger
from app.database.models import DocumentChunk, IngestionJob
from app.database.repositories import AuditRepository, DocumentRepository
from app.database.session import DatabaseManager
from app.embeddings.embedding_service import get_embedding_service
from app.ingestion.extraction import extract_document
from app.processing.chunker import build_chunks
from app.processing.cleaner import clean_segments
from app.vectorstore.client import VectorStoreClient
from app.vectorstore.indexing import VectorIndexer

logger = get_logger(__name__)


def process_ingestion_job(
    document_id: str,
    job_id: str,
    db_manager: DatabaseManager,
    vector_client: VectorStoreClient,
    settings: Settings,
    max_attempts: int = 2,
) -> None:
    """Execute extract -> clean -> chunk -> embed -> index with retries and cleanup."""
    t0 = time.perf_counter()
    embeddings = get_embedding_service(settings)
    indexer = VectorIndexer(vector_client, embeddings)

    with db_manager.SessionLocal() as db:
        doc_repo = DocumentRepository(db)
        audit_repo = AuditRepository(db)
        doc = doc_repo.get_by_id(document_id)
        job = db.get(IngestionJob, job_id)

        if not doc or not job:
            logger.warning("Ingestion skipped; document=%s or job=%s missing", document_id, job_id)
            return

        doc_repo.update_document_status(document_id, status="processing")
        job.status = "processing"
        job.started_at = datetime.now(timezone.utc)
        db.commit()

        last_error = ""
        for attempt in range(1, max_attempts + 1):
            job.attempts = attempt
            db.commit()
            try:
                file_path = Path(doc.object_key)
                if not file_path.exists():
                    raise FileNotFoundError(f"Stored file missing at {file_path}")

                extraction = extract_document(file_path)
                cleaned = clean_segments(extraction.segments)
                if not cleaned:
                    raise ValueError(
                        "No readable text could be extracted (file may be empty or scanned without OCR)."
                    )

                chunks = build_chunks(
                    segments=cleaned,
                    document_id=doc.document_id,
                    owner_id=doc.owner_id,
                    tenant_id=doc.tenant_id,
                    file_name=doc.file_name,
                    chunk_size=settings.chunk_size,
                    chunk_overlap=settings.chunk_overlap,
                )
                if not chunks:
                    raise ValueError("Document produced zero searchable chunks after cleaning.")

                # Remove any stale vectors before upserting (safe for reindex and retries)
                indexer.delete_document_vectors(doc.document_id)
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
                doc_repo.update_document_status(
                    doc.document_id,
                    status="completed",
                    page_count=extraction.page_count,
                    chunk_count=len(chunks),
                    error_message=(
                        "Some pages had low text and may require OCR review."
                        if extraction.needs_ocr_review
                        else None
                    ),
                )

                job.status = "completed"
                job.error = None
                job.completed_at = datetime.now(timezone.utc)
                db.commit()

                elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
                audit_repo.log(
                    actor_id=doc.owner_id,
                    action="document_indexed",
                    outcome="success",
                    resource_id=doc.document_id,
                    details=f"pages={extraction.page_count}, chunks={len(chunks)}, duration_ms={elapsed_ms}",
                )
                logger.info(
                    "Ingestion completed",
                    extra={
                        "extra_fields": {
                            "document_id": doc.document_id,
                            "pages": extraction.page_count,
                            "chunks": len(chunks),
                            "duration_ms": elapsed_ms,
                        }
                    },
                )
                return
            except Exception as exc:
                last_error = str(exc)
                logger.warning(
                    "Ingestion attempt %s/%s failed for document %s: %s",
                    attempt,
                    max_attempts,
                    document_id,
                    exc,
                )

        # All attempts exhausted
        doc_repo.update_document_status(
            doc.document_id,
            status="failed",
            error_message=last_error,
        )
        job.status = "failed"
        job.error = last_error
        job.completed_at = datetime.now(timezone.utc)
        db.commit()

        audit_repo.log(
            actor_id=doc.owner_id,
            action="document_indexed",
            outcome="error",
            resource_id=doc.document_id,
            details=last_error,
        )
