"""Service health check endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings
from app.dependencies import get_db, get_settings_dep, get_vector_client
from app.vectorstore.client import VectorStoreClient

router = APIRouter(tags=["health"])


@router.get("/")
def root_info(settings: Settings = Depends(get_settings_dep)) -> dict:
    """Friendly root endpoint pointing to Swagger UI and health check."""
    return {
        "service": settings.app_name,
        "status": "running",
        "docs_url": "/docs",
        "health_url": "/health",
        "dashboard_url": "http://localhost:5173",
    }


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
        "auth_required": settings.auth_required,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "embedding_model": settings.embedding_model_name,
        "indexed_vectors": vector_count,
    }
