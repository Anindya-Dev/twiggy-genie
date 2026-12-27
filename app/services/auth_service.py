"""Authentication and user profile business services."""

import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import EvalTokenRequest, RegisterRequest, UpdateProfileRequest


def _normalize_allergens(allergens: list[str]) -> list[str]:
    return sorted({item.strip().lower() for item in allergens if item.strip()})


class AuthService:
    """Service layer for user registration, login, and eval user provisioning."""

    @staticmethod
    async def register_user(db: AsyncSession, payload: RegisterRequest) -> tuple[User, str]:
        """Register a new user, persist profile, and return (user, jwt_token)."""
        normalized_email = payload.email.strip().lower()
        existing = await db.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise ConflictError("Email is already registered", code="email_exists")

        user = User(
            email=normalized_email,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name.strip(),
            diet=payload.diet,
            allergens=_normalize_allergens(payload.allergens),
            city=payload.city.strip(),
            address=payload.address.strip(),
            budget=payload.budget,
            lat=payload.lat,
            lng=payload.lng,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

        token = create_access_token(subject=user.id)
        return user, token

    @staticmethod
    async def authenticate_user(db: AsyncSession, email: str, password: str) -> tuple[User, str]:
        """Verify credentials and return (user, jwt_token)."""
        normalized_email = email.strip().lower()
        user = await db.scalar(select(User).where(User.email == normalized_email))
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthenticationError("Invalid email or password", code="invalid_credentials")
        if not user.is_active:
            raise AuthenticationError("User account is inactive", code="inactive_user")

        token = create_access_token(subject=user.id)
        return user, token

    @staticmethod
    async def create_eval_user_and_token(
        db: AsyncSession,
        payload: EvalTokenRequest,
    ) -> tuple[User, str]:
        """Create a fresh evaluation user with full profile and return (user, jwt_token)."""
        unique_email = f"eval-{uuid.uuid4()}@twiggy-eval.example.com"
        random_secret = secrets.token_urlsafe(32)

        user = User(
            email=unique_email,
            hashed_password=hash_password(random_secret),
            full_name=payload.full_name.strip(),
            diet=payload.diet,
            allergens=_normalize_allergens(payload.allergens),
            city=payload.city.strip(),
            address=payload.address.strip(),
            budget=payload.budget,
            lat=payload.lat,
            lng=payload.lng,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

        token = create_access_token(subject=user.id)
        return user, token

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: str) -> User:
        """Fetch an active user by ID or raise NotFoundError."""
        user = await db.get(User, user_id)
        if user is None:
            raise NotFoundError("User not found", code="user_not_found")
        return user

    @staticmethod
    async def update_profile(
        db: AsyncSession,
        user: User,
        payload: UpdateProfileRequest,
    ) -> User:
        """Update the authenticated user's dietary, allergen, city, address, and budget."""
        if payload.diet is not None:
            user.diet = payload.diet
        if payload.allergens is not None:
            user.allergens = _normalize_allergens(payload.allergens)
        if payload.city is not None:
            user.city = payload.city.strip()
        if payload.address is not None:
            user.address = payload.address.strip()
        if payload.clear_budget:
            user.budget = None
        elif payload.budget is not None:
            user.budget = payload.budget

        await db.commit()
        await db.refresh(user)
        return user
