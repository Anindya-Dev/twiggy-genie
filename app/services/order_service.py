"""Order placement and deterministic order-lifecycle state machine service."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    PolicyViolationError,
)
from app.models.catalog import Dish, Restaurant
from app.models.commerce import Cart, Order, OrderItem
from app.models.user import User
from app.schemas.commerce import OrderItemResponse, OrderResponse, OrderStatus
from app.services.eta_service import estimate_delivery_eta, resolve_user_coords

VALID_ORDER_TRANSITIONS: dict[str, set[str]] = {
    "PLACED": {"CONFIRMED", "CANCELLED"},
    "CONFIRMED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"OUT_FOR_DELIVERY"},
    "OUT_FOR_DELIVERY": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}

NEXT_LIFECYCLE_STAGE: dict[str, OrderStatus] = {
    "PLACED": "CONFIRMED",
    "CONFIRMED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}


def _to_order_response(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        status=order.status,  # type: ignore[arg-type]
        total_amount=order.total_amount,
        estimated_delivery_minutes=order.estimated_delivery_minutes,
        idempotency_key=order.idempotency_key,
        created_at=order.created_at,
        updated_at=order.updated_at,
        items=[
            OrderItemResponse(
                id=item.id,
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                unit_price=item.unit_price,
                quantity=item.quantity,
                line_total=item.unit_price * item.quantity,
            )
            for item in order.items
        ],
    )


class OrderService:
    """Service layer for order creation, idempotency, and state machine transitions."""

    @staticmethod
    async def place_order(
        db: AsyncSession,
        user: User,
        idempotency_key: str,
    ) -> OrderResponse:
        """Create an order transactionally from the user's cart with idempotency support."""
        existing_order = await db.scalar(
            select(Order)
            .where(Order.idempotency_key == idempotency_key)
            .options(selectinload(Order.items))
        )
        if existing_order is not None:
            if existing_order.user_id != user.id:
                raise ConflictError("Idempotency key already used", code="idempotency_conflict")
            return _to_order_response(existing_order)

        cart = await db.scalar(
            select(Cart)
            .where(Cart.user_id == user.id)
            .options(selectinload(Cart.items))
        )
        if cart is None or not cart.items or not cart.restaurant_id:
            raise PolicyViolationError("Cannot place order with an empty cart", code="empty_cart")

        restaurant = await db.get(Restaurant, cart.restaurant_id)
        if restaurant is None:
            raise NotFoundError("Restaurant not found", code="restaurant_not_found")
        if not restaurant.is_open:
            raise PolicyViolationError(
                f"Restaurant '{restaurant.name}' is currently closed",
                code="restaurant_closed",
            )

        dish_ids = [item.dish_id for item in cart.items]
        dishes = list((await db.scalars(select(Dish).where(Dish.id.in_(dish_ids)))).all())
        dishes_by_id = {d.id: d for d in dishes}

        total_amount = 0
        max_prep_minutes = 0
        order_items: list[OrderItem] = []

        for cart_item in cart.items:
            dish = dishes_by_id.get(cart_item.dish_id)
            if dish is None:
                raise NotFoundError(f"Dish '{cart_item.dish_id}' not found", code="dish_not_found")
            total_amount += dish.price * cart_item.quantity
            max_prep_minutes = max(max_prep_minutes, dish.prep_minutes)
            order_items.append(
                OrderItem(
                    dish_id=dish.id,
                    dish_name=dish.name,
                    unit_price=dish.price,
                    quantity=cart_item.quantity,
                )
            )

        u_lat, u_lng = resolve_user_coords(
            city=user.city,
            user_lat=user.lat,
            user_lng=user.lng,
            fallback_lat=restaurant.lat,
            fallback_lng=restaurant.lng,
        )
        eta_minutes = estimate_delivery_eta(
            max_prep_minutes, restaurant.lat, restaurant.lng, u_lat, u_lng
        )

        order = Order(
            user_id=user.id,
            restaurant_id=restaurant.id,
            status="PLACED",
            total_amount=total_amount,
            estimated_delivery_minutes=eta_minutes,
            idempotency_key=idempotency_key,
            items=order_items,
        )
        db.add(order)

        for item in list(cart.items):
            await db.delete(item)
        cart.items.clear()
        cart.restaurant_id = None
        cart.version += 1

        await db.commit()
        await db.refresh(order, attribute_names=["items", "updated_at", "status"])
        return _to_order_response(order)

    @staticmethod
    async def get_order(db: AsyncSession, user_id: str, order_id: str) -> OrderResponse:
        """Fetch an order by ID, enforcing per-user ownership."""
        order = await db.scalar(
            select(Order)
            .where(Order.id == order_id)
            .options(selectinload(Order.items))
        )
        if order is None:
            raise NotFoundError(f"Order '{order_id}' not found", code="order_not_found")
        if order.user_id != user_id:
            raise AuthorizationError("Cannot access another user's order")
        return _to_order_response(order)

    @staticmethod
    async def list_orders(db: AsyncSession, user_id: str) -> list[OrderResponse]:
        """List all orders belonging to the authenticated user."""
        stmt = (
            select(Order)
            .where(Order.user_id == user_id)
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc())
        )
        orders = list((await db.scalars(stmt)).all())
        return [_to_order_response(o) for o in orders]

    @staticmethod
    async def advance_order_status(
        db: AsyncSession,
        user_id: str,
        order_id: str,
        target_status: OrderStatus | None = None,
    ) -> OrderResponse:
        """Advance or transition an order deterministically along valid state transitions."""
        order = await db.scalar(
            select(Order)
            .where(Order.id == order_id)
            .options(selectinload(Order.items))
        )
        if order is None:
            raise NotFoundError(f"Order '{order_id}' not found", code="order_not_found")
        if order.user_id != user_id:
            raise AuthorizationError("Cannot modify another user's order")

        if target_status is None:
            next_status = NEXT_LIFECYCLE_STAGE.get(order.status)
            if next_status is None:
                raise ConflictError(
                    f"Order in terminal status '{order.status}' cannot advance",
                    code="invalid_state_transition",
                )
            order.status = next_status
        else:
            allowed = VALID_ORDER_TRANSITIONS.get(order.status, set())
            if target_status not in allowed:
                raise ConflictError(
                    f"Cannot transition order from '{order.status}' to '{target_status}'",
                    code="invalid_state_transition",
                )
            order.status = target_status

        await db.commit()
        await db.refresh(order, attribute_names=["items", "updated_at", "status"])
        return _to_order_response(order)
