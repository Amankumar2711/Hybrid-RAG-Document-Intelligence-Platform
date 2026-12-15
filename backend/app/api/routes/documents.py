"""Document upload, listing, inspection, deletion, and re-indexing routes."""

from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.schemas.documents import (
    DocumentListResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.config import Settings
from app.core.exceptions import ResourceNotFoundError
from app.database.models import Document, User, new_id
from app.database.repositories import AuditRepository, DocumentRepository
from app.database.session import DatabaseManager
from app.dependencies import (
    enforce_rate_limit,
    get_current_user,
    get_db,
    get_db_manager,
    get_embeddings_dep,
    get_settings_dep,
    get_vector_client,
)
from app.embeddings.embedding_service import EmbeddingService
from app.ingestion.validation import save_upload_bytes, validate_upload
from app.vectorstore.client import VectorStoreClient
from app.vectorstore.indexing import VectorIndexer
from app.workers.ingestion_worker import process_ingestion_job

router = APIRouter(prefix="/documents", tags=["documents"])


def _to_doc_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        document_id=doc.document_id,
        file_name=doc.file_name,
        mime_type=doc.mime_type,
        size_bytes=doc.size_bytes,
        page_count=doc.page_count,
        chunk_count=doc.chunk_count,
        status=doc.status,
        checksum=doc.checksum,
        error_message=doc.error_message,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    db_manager: DatabaseManager = Depends(get_db_manager),
    vector_client: VectorStoreClient = Depends(get_vector_client),
    settings: Settings = Depends(get_settings_dep),
) -> DocumentUploadResponse:
    """Validate, store, and queue an uploaded document for asynchronous ingestion."""
    content = await file.read()
    validated = validate_upload(file.filename or "document", content, settings)

    repo = DocumentRepository(db)
    audit = AuditRepository(db)

    if repo.count_by_owner(current_user.user_id) >= settings.max_documents_per_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Document quota reached (max {settings.max_documents_per_user} documents).",
        )

    # Idempotency check via SHA-256 checksum scoped to the same owner
    existing = repo.get_by_checksum(current_user.user_id, validated.checksum)
    if existing and existing.status in ("queued", "processing", "completed"):
        audit.log(
            actor_id=current_user.user_id,
            action="document_upload_deduplicated",
            outcome="success",
            resource_id=existing.document_id,
        )
        return DocumentUploadResponse(
            document_id=existing.document_id,
            job_id="deduplicated",
            file_name=existing.file_name,
            status=existing.status,
            deduplicated=True,
        )

    doc_id = new_id("doc")
    stored_path = save_upload_bytes(
        storage_dir=settings.storage_dir,
        owner_id=current_user.user_id,
        document_id=doc_id,
        extension=validated.extension,
        content=content,
    )

    doc = repo.create(
        owner_id=current_user.user_id,
        tenant_id=current_user.tenant_id,
        file_name=validated.safe_file_name,
        mime_type=validated.mime_type,
        size_bytes=validated.size_bytes,
        object_key=str(stored_path),
        checksum=validated.checksum,
        document_id=doc_id,
    )
    job = repo.create_job(doc.document_id)
    audit.log(
        actor_id=current_user.user_id,
        action="document_upload",
        outcome="success",
        resource_id=doc.document_id,
        details=validated.safe_file_name,
    )

    background_tasks.add_task(
        process_ingestion_job,
        doc.document_id,
        job.job_id,
        db_manager,
        vector_client,
        settings,
    )

    return DocumentUploadResponse(
        document_id=doc.document_id,
        job_id=job.job_id,
        file_name=doc.file_name,
        status=doc.status,
        deduplicated=False,
    )


@router.get("", response_model=DocumentListResponse)
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List documents owned by the authenticated user."""
    docs = DocumentRepository(db).list_owned(current_user.user_id, current_user.tenant_id)
    return DocumentListResponse(
        documents=[_to_doc_response(d) for d in docs],
        total=len(docs),
    )


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Return metadata and indexing status for an owned document."""
    doc = DocumentRepository(db).get_owned(
        document_id, current_user.user_id, current_user.tenant_id
    )
    if not doc:
        raise ResourceNotFoundError("Document not found")
    return _to_doc_response(doc)


@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    vector_client: VectorStoreClient = Depends(get_vector_client),
    embeddings: EmbeddingService = Depends(get_embeddings_dep),
) -> dict:
    """Delete an owned document's stored file, relational records, and vector embeddings."""
    repo = DocumentRepository(db)
    doc = repo.get_owned(document_id, current_user.user_id, current_user.tenant_id)
    if not doc:
        raise ResourceNotFoundError("Document not found")

    VectorIndexer(vector_client, embeddings).delete_document_vectors(doc.document_id)

    stored_path = Path(doc.object_key)
    if stored_path.exists():
        stored_path.unlink(missing_ok=True)

    repo.delete_document(doc)
    AuditRepository(db).log(
        actor_id=current_user.user_id,
        action="document_delete",
        outcome="success",
        resource_id=document_id,
    )
    return {"status": "deleted", "document_id": document_id}


@router.post(
    "/{document_id}/reindex",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_rate_limit)],
)
def reindex_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    db_manager: DatabaseManager = Depends(get_db_manager),
    vector_client: VectorStoreClient = Depends(get_vector_client),
    embeddings: EmbeddingService = Depends(get_embeddings_dep),
    settings: Settings = Depends(get_settings_dep),
) -> DocumentUploadResponse:
    """Rebuild chunks and vector embeddings for an owned document."""
    repo = DocumentRepository(db)
    doc = repo.get_owned(document_id, current_user.user_id, current_user.tenant_id)
    if not doc:
        raise ResourceNotFoundError("Document not found")

    VectorIndexer(vector_client, embeddings).delete_document_vectors(doc.document_id)
    repo.update_document_status(doc.document_id, status="queued", error_message=None)
    job = repo.create_job(doc.document_id)

    AuditRepository(db).log(
        actor_id=current_user.user_id,
        action="document_reindex",
        outcome="success",
        resource_id=doc.document_id,
    )

    background_tasks.add_task(
        process_ingestion_job,
        doc.document_id,
        job.job_id,
        db_manager,
        vector_client,
        settings,
    )
    return DocumentUploadResponse(
        document_id=doc.document_id,
        job_id=job.job_id,
        file_name=doc.file_name,
        status="queued",
        deduplicated=False,
    )
