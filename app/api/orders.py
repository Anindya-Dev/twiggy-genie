"""Order confirmation, placement, and lifecycle endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import AuthorizationError
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import (
    AdvanceOrderRequest,
    OrderConfirmationResponse,
    OrderResponse,
    PlaceOrderRequest,
)
from app.services.order_service import OrderService

orders_router = APIRouter(prefix="/api/v1/orders", tags=["orders"])


@orders_router.post(
    "/confirm",
    response_model=OrderConfirmationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def confirm_order(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderConfirmationResponse:
    """Validate cart policies and issue a single-use, expiring confirmation ID."""
    return await OrderService.confirm_order(db=db, user=current_user)


@orders_router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def place_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    """Place an order from the authenticated user's active cart using a confirmation ID."""
    return await OrderService.place_order(
        db=db,
        user=current_user,
        idempotency_key=payload.idempotency_key,
        confirmation_id=payload.confirmation_id,
        high_value_confirmed=payload.high_value_confirmed,
    )


@orders_router.get("", response_model=list[OrderResponse])
async def list_orders(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OrderResponse]:
    """List orders belonging to the authenticated user."""
    return await OrderService.list_orders(db=db, user_id=current_user.id)


@orders_router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    """Get a specific order belonging to the authenticated user."""
    return await OrderService.get_order(db=db, user_id=current_user.id, order_id=order_id)


@orders_router.post("/{order_id}/advance", response_model=OrderResponse)
async def advance_order(
    order_id: str,
    payload: AdvanceOrderRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    """Advance an order deterministically along its lifecycle state machine (dev/test only)."""
    if get_settings().environment == "production":
        raise AuthorizationError("Manual order status advancement is disabled in production")
    target = payload.target_status if payload else None
    return await OrderService.advance_order_status(
        db=db,
        user_id=current_user.id,
        order_id=order_id,
        target_status=target,
    )
