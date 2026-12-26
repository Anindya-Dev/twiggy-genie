"""Pydantic schemas for Cart and Order commerce endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

OrderStatus = Literal[
    "PLACED",
    "CONFIRMED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]


class AddToCartRequest(BaseModel):
    """Request payload to add a dish to the user's cart."""

    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1, gt=0, le=50)
    expected_version: int | None = Field(default=None, ge=1)


class UpdateCartItemRequest(BaseModel):
    """Request payload to update a cart item's quantity (0 removes it)."""

    quantity: int = Field(ge=0, le=50)
    expected_version: int | None = Field(default=None, ge=1)


class CartItemResponse(BaseModel):
    """Cart line item with dynamically computed line total."""

    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    unit_price: int
    quantity: int
    line_total: int


class CartResponse(BaseModel):
    """Full shopping cart with dynamically computed subtotal."""

    id: str
    user_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    version: int
    items: list[CartItemResponse]
    total_items: int
    subtotal: int


class OrderConfirmationResponse(BaseModel):
    """Single-use, expiring confirmation token response for checkout."""

    confirmation_id: str
    total_amount: int
    requires_high_value_reconfirm: bool
    expires_at: datetime


class PlaceOrderRequest(BaseModel):
    """Request payload for placing an order from the active cart."""

    idempotency_key: str = Field(min_length=1, max_length=128)
    confirmation_id: str = Field(min_length=1, max_length=64)
    high_value_confirmed: bool = False


class AdvanceOrderRequest(BaseModel):
    """Optional target status for deterministic order lifecycle simulation."""

    target_status: OrderStatus | None = None


class OrderItemResponse(BaseModel):
    """Immutable snapshot of an ordered item."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int


class OrderResponse(BaseModel):
    """Order representation including status and itemized receipt."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    restaurant_id: str
    status: OrderStatus
    total_amount: int
    estimated_delivery_minutes: int
    idempotency_key: str
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse]

