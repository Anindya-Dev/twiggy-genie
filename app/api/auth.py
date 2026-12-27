"""Authentication, profile, and evaluation token endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import AuthorizationError
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    EvalTokenRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserProfileResponse,
)
from app.services.auth_service import AuthService

auth_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
eval_router = APIRouter(prefix="/api/eval", tags=["eval"])


@auth_router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Register a new user and return an access token."""
    user, token = await AuthService.register_user(db, payload)
    return TokenResponse(
        access_token=token,
        user=UserProfileResponse.model_validate(user),
    )


@auth_router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate an existing user and return an access token."""
    user, token = await AuthService.authenticate_user(db, payload.email, payload.password)
    return TokenResponse(
        access_token=token,
        user=UserProfileResponse.model_validate(user),
    )


@auth_router.get("/me", response_model=UserProfileResponse)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
) -> UserProfileResponse:
    """Return the authenticated user's profile."""
    return UserProfileResponse.model_validate(current_user)


@auth_router.patch("/me", response_model=UserProfileResponse)
async def update_my_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    """Update the authenticated user's dietary, allergen, city, address, and budget."""
    updated = await AuthService.update_profile(db, current_user, payload)
    return UserProfileResponse.model_validate(updated)


@auth_router.get("/users/{user_id}", response_model=UserProfileResponse)
async def get_user_profile_by_id(
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    """Return a user's profile only if it belongs to the authenticated user."""
    if current_user.id != user_id:
        raise AuthorizationError("Cannot access another user's profile")
    user = await AuthService.get_user_by_id(db, user_id)
    return UserProfileResponse.model_validate(user)


@eval_router.post(
    "/token",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def issue_eval_token(
    payload: EvalTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Provision a fresh evaluation user with full profile and issue a valid JWT."""
    settings = get_settings()
    if not settings.enable_eval_endpoint:
        raise AuthorizationError("Evaluation endpoint is disabled", code="eval_disabled")

    user, token = await AuthService.create_eval_user_and_token(db, payload)
    return TokenResponse(
        access_token=token,
        user=UserProfileResponse.model_validate(user),
    )

