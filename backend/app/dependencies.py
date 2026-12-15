"""FastAPI dependency injection providers for DB, auth, rate limiting, and RAG services."""

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.exceptions import UnauthorizedError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import decode_access_token, hash_password
from app.database.models import User
from app.database.repositories import UserRepository
from app.database.session import DatabaseManager
from app.embeddings.embedding_service import EmbeddingService, get_embedding_service
from app.rag.llm_provider import BaseLLMProvider, get_llm_provider
from app.rag.pipeline import RagPipeline
from app.vectorstore.client import VectorStoreClient
from app.vectorstore.retrieval import HybridRetriever

bearer_scheme = HTTPBearer(auto_error=False)


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_db_manager(request: Request) -> DatabaseManager:
    return request.app.state.db_manager


def get_vector_client(request: Request) -> VectorStoreClient:
    return request.app.state.vector_client


def get_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    return request.app.state.rate_limiter


def get_db(request: Request) -> Session:
    db_manager: DatabaseManager = request.app.state.db_manager
    yield from db_manager.get_session()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> User:
    if not credentials or not credentials.credentials:
        if not settings.auth_required:
            repo = UserRepository(db)
            guest = repo.get_by_username(settings.default_guest_username)
            if not guest:
                guest = repo.create(
                    username=settings.default_guest_username,
                    hashed_password=hash_password("local-workspace-session"),
                )
            return guest
        raise UnauthorizedError("Missing bearer token")
    payload = decode_access_token(credentials.credentials, settings)
    user_id = str(payload["sub"])
    user = UserRepository(db).get_by_id(user_id)
    if not user:
        raise UnauthorizedError("Authenticated user no longer exists")
    return user


def enforce_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> None:
    limiter.check(f"user:{current_user.user_id}")


def get_embeddings_dep(settings: Settings = Depends(get_settings_dep)) -> EmbeddingService:
    return get_embedding_service(settings)


def get_llm_dep(settings: Settings = Depends(get_settings_dep)) -> BaseLLMProvider:
    return get_llm_provider(settings)


def get_rag_pipeline(
    settings: Settings = Depends(get_settings_dep),
    vector_client: VectorStoreClient = Depends(get_vector_client),
    embeddings: EmbeddingService = Depends(get_embeddings_dep),
    llm: BaseLLMProvider = Depends(get_llm_dep),
) -> RagPipeline:
    retriever = HybridRetriever(vector_client, embeddings)
    return RagPipeline(settings=settings, retriever=retriever, llm=llm)
