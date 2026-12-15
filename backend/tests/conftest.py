"""Shared pytest fixtures for unit, integration, and API tests."""

from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Create isolated per-test Settings with hash embeddings and mock grounded LLM."""
    return Settings(
        app_env="test",
        debug=True,
        auth_required=True,
        jwt_secret_key="test-secret-key-at-least-32-chars-long",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        storage_dir=tmp_path / "uploads",
        chroma_persist_dir=tmp_path / "chroma",
        chroma_collection_name="test_collection",
        embedding_provider="hash",
        embedding_dimensions=128,
        llm_provider="mock",
        max_upload_size_mb=1,
        rate_limit_requests_per_minute=200,
    )


@pytest.fixture()
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    """FastAPI TestClient backed by isolated temporary storage and DB."""
    app = create_app(test_settings)
    with TestClient(app) as tc:
        yield tc
