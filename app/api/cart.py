"""Shopping cart endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import AddToCartRequest, CartResponse, UpdateCartItemRequest
from app.services.cart_service import CartService

cart_router = APIRouter(prefix="/api/v1/cart", tags=["cart"])


@cart_router.get("", response_model=CartResponse)
async def get_cart(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartResponse:
    """Return the authenticated user's cart with dynamic totals."""
    return await CartService.get_cart(db=db, user_id=current_user.id)


@cart_router.post("/items", response_model=CartResponse)
async def add_to_cart(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartResponse:
    """Add a dish to the authenticated user's cart."""
    return await CartService.add_to_cart(
        db=db,
        user=current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        expected_version=payload.expected_version,
    )


@cart_router.patch("/items/{dish_id}", response_model=CartResponse)
async def update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartResponse:
    """Update a cart item's quantity (0 removes the item)."""
    return await CartService.update_item_quantity(
        db=db,
        user=current_user,
        dish_id=dish_id,
        quantity=payload.quantity,
        expected_version=payload.expected_version,
    )


@cart_router.delete("", response_model=CartResponse)
async def clear_cart(
    expected_version: int | None = Query(default=None, ge=1),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartResponse:
    """Clear all items from the authenticated user's cart."""
    return await CartService.clear_cart(
        db=db,
        user_id=current_user.id,
        expected_version=expected_version,
    )
