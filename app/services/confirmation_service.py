"""Single-use, expiring order confirmation token service."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    PolicyViolationError,
)
from app.models.catalog import Dish, Restaurant
from app.models.commerce import Cart, OrderConfirmation
from app.models.user import User
from app.services.policy_service import PolicyService


def compute_cart_snapshot_hash(
    restaurant_id: str,
    items: list[tuple[str, int, int]],
) -> str:
    """Compute a deterministic SHA-256 hash of (restaurant_id, sorted(dish_id, qty, price))."""
    payload = {
        "restaurant_id": restaurant_id,
        "items": sorted(items, key=lambda x: x[0]),
    }
    encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g., from SQLite) to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ConfirmationService:
    """Service layer for generating and atomically consuming OrderConfirmation tokens."""

    @staticmethod
    async def create_confirmation(
        db: AsyncSession,
        user: User,
        cart: Cart,
        restaurant: Restaurant,
        dishes_by_id: dict[str, Dish],
    ) -> OrderConfirmation:
        """Validate policies and mint a single-use, expiring confirmation token."""
        if not cart.items or not cart.restaurant_id:
            raise PolicyViolationError("Cannot confirm an empty cart", code="empty_cart")

        total_amount = PolicyService.validate_cart_policies(
            user=user,
            restaurant=restaurant,
            items=list(cart.items),
            dishes_by_id=dishes_by_id,
        )

        snapshot_items = [
            (item.dish_id, item.quantity, dishes_by_id[item.dish_id].price)
            for item in cart.items
        ]
        snapshot_hash = compute_cart_snapshot_hash(restaurant.id, snapshot_items)

        settings = get_settings()
        requires_high_value = total_amount > settings.high_value_order_threshold
        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=settings.confirmation_expire_minutes
        )

        confirmation = OrderConfirmation(
            id=secrets.token_urlsafe(32),
            user_id=user.id,
            cart_snapshot_hash=snapshot_hash,
            total_amount=total_amount,
            requires_high_value_reconfirm=requires_high_value,
            is_used=False,
            expires_at=expires_at,
        )
        db.add(confirmation)
        await db.commit()
        await db.refresh(confirmation)
        return confirmation

    @staticmethod
    async def consume_confirmation(
        db: AsyncSession,
        user_id: str,
        confirmation_id: str,
        expected_hash: str,
        high_value_confirmed: bool,
    ) -> OrderConfirmation:
        """Validate and atomically mark a confirmation token as used inside the caller's tx."""
        confirmation = await db.get(OrderConfirmation, confirmation_id)
        if confirmation is None:
            raise NotFoundError("Invalid confirmation ID", code="invalid_confirmation")
        if confirmation.user_id != user_id:
            raise AuthorizationError("Confirmation ID belongs to another user")
        if confirmation.is_used:
            raise ConflictError(
                "Confirmation ID has already been used",
                code="confirmation_already_used",
            )
        if _ensure_utc(confirmation.expires_at) < datetime.now(timezone.utc):
            raise PolicyViolationError(
                "Confirmation ID has expired; please confirm again",
                code="confirmation_expired",
            )
        if confirmation.cart_snapshot_hash != expected_hash:
            raise PolicyViolationError(
                "Cart has changed since confirmation; please confirm again",
                code="confirmation_mismatch",
            )
        if confirmation.requires_high_value_reconfirm and not high_value_confirmed:
            raise PolicyViolationError(
                "Orders above threshold require explicit high-value re-confirmation",
                code="high_value_confirmation_required",
            )

        stmt = (
            update(OrderConfirmation)
            .where(
                OrderConfirmation.id == confirmation_id,
                OrderConfirmation.user_id == user_id,
                OrderConfirmation.is_used.is_(False),
            )
            .values(is_used=True)
        )
        result = await db.execute(stmt)
        if result.rowcount != 1:
            raise ConflictError(
                "Confirmation ID has already been used",
                code="confirmation_already_used",
            )

        confirmation.is_used = True
        return confirmation

