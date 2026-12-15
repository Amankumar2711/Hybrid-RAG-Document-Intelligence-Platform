"""Service health check endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings
from app.dependencies import get_db, get_settings_dep, get_vector_client
from app.vectorstore.client import VectorStoreClient

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
    vector_client: VectorStoreClient = Depends(get_vector_client),
) -> dict:
    """Verify API, relational DB, and vector store readiness."""
    db.execute(text("SELECT 1"))
    vector_count = vector_client.count()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.app_env,
        "llm_provider": settings.llm_provider,
        "embedding_model": settings.embedding_model_name,
        "indexed_vectors": vector_count,
    }
