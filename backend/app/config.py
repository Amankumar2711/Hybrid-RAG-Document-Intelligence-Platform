"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Typed application configuration."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "RAG Chat With Your Documents"
    app_env: str = "development"
    debug: bool = False
    api_prefix: str = ""
    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Security & Auth
    auth_required: bool = True
    default_guest_username: str = "workspace_user"
    jwt_secret_key: str = "dev-secret-change-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 1440
    rate_limit_requests_per_minute: int = 60

    # Database
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'storage' / 'rag_app.db').as_posix()}"

    # Storage & Upload validation
    storage_dir: Path = PROJECT_ROOT / "storage" / "uploads"
    max_upload_size_mb: int = 25
    max_documents_per_user: int = 100
    allowed_extensions: List[str] = Field(
        default_factory=lambda: [
            ".pdf",
            ".docx",
            ".txt",
            ".md",
            ".html",
            ".htm",
            ".csv",
            ".xlsx",
        ]
    )

    # Vector Store
    chroma_persist_dir: Path = PROJECT_ROOT / "storage" / "chroma_data"
    chroma_collection_name: str = "documents_bge_small_v1"

    # Embeddings
    embedding_provider: str = "sentence_transformers"  # "sentence_transformers" | "hash"
    embedding_model_name: str = "BAAI/bge-small-en-v1.5"
    embedding_dimensions: int = 384

    # Chunking
    chunk_size: int = 900
    chunk_overlap: int = 150

    # Retrieval & Reranking
    retrieval_top_k: int = 8
    hybrid_search_enabled: bool = True
    hybrid_candidates: int = 20
    reranker_enabled: bool = False
    reranker_model_name: str = "BAAI/bge-reranker-base"
    max_context_tokens: int = 3000

    # LLM Provider
    llm_provider: str = "mock"  # "mock" | "openai" | "gemini" | "ollama"
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.1
    llm_max_tokens: int = 1024
    llm_timeout_seconds: float = 60.0
    query_rewrite_enabled: bool = False

    # OpenAI-compatible
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"

    # Gemini
    gemini_api_key: str = ""

    # Ollama
    ollama_base_url: str = "http://localhost:11434"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
