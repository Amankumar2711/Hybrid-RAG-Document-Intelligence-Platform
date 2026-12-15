"""Authentication endpoints: register, login, and current user profile."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserProfile
from app.config import Settings
from app.core.exceptions import UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.database.models import User
from app.database.repositories import AuditRepository, UserRepository
from app.dependencies import get_current_user, get_db, get_settings_dep

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_profile(user: User) -> UserProfile:
    return UserProfile(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        tenant_id=user.tenant_id,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> TokenResponse:
    """Create a new user account and issue a bearer token."""
    repo = UserRepository(db)
    existing = repo.get_by_username(payload.username.strip())
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already taken",
        )

    user = repo.create(
        username=payload.username.strip(),
        hashed_password=hash_password(payload.password),
        email=payload.email.strip() if payload.email else None,
    )
    AuditRepository(db).log(
        actor_id=user.user_id,
        action="user_register",
        outcome="success",
        resource_id=user.user_id,
    )
    token = create_access_token(
        subject=user.user_id,
        settings=settings,
        extra_claims={"username": user.username, "tenant_id": user.tenant_id},
    )
    return TokenResponse(access_token=token, user=_to_profile(user))


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> TokenResponse:
    """Verify credentials and return a signed JWT token."""
    repo = UserRepository(db)
    user = repo.get_by_username(payload.username.strip())
    if not user or not verify_password(payload.password, user.hashed_password):
        raise UnauthorizedError("Invalid username or password")

    AuditRepository(db).log(
        actor_id=user.user_id,
        action="user_login",
        outcome="success",
        resource_id=user.user_id,
    )
    token = create_access_token(
        subject=user.user_id,
        settings=settings,
        extra_claims={"username": user.username, "tenant_id": user.tenant_id},
    )
    return TokenResponse(access_token=token, user=_to_profile(user))


@router.get("/me", response_model=UserProfile)
def get_me(current_user: User = Depends(get_current_user)) -> UserProfile:
    """Return the currently authenticated user's profile."""
    return _to_profile(current_user)
