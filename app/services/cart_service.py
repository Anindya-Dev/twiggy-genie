"""Shopping cart service with dynamic pricing and single-restaurant enforcement."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ConflictError, NotFoundError, PolicyViolationError
from app.models.catalog import Dish, Restaurant
from app.models.commerce import Cart, CartItem
from app.schemas.commerce import CartItemResponse, CartResponse


class CartService:
    """Service layer for managing per-user shopping carts."""

    @staticmethod
    async def _get_or_create_cart_orm(db: AsyncSession, user_id: str) -> Cart:
        stmt = (
            select(Cart)
            .where(Cart.user_id == user_id)
            .options(selectinload(Cart.items))
        )
        cart = await db.scalar(stmt)
        if cart is None:
            cart = Cart(user_id=user_id, restaurant_id=None, version=1)
            db.add(cart)
            await db.flush()
            await db.refresh(cart, attribute_names=["items"])
        return cart

    @staticmethod
    async def _build_cart_response(db: AsyncSession, cart: Cart) -> CartResponse:
        restaurant_name: str | None = None
        if cart.restaurant_id:
            restaurant = await db.get(Restaurant, cart.restaurant_id)
            restaurant_name = restaurant.name if restaurant else None

        dish_ids = [item.dish_id for item in cart.items]
        dishes_by_id: dict[str, Dish] = {}
        if dish_ids:
            dishes = list((await db.scalars(select(Dish).where(Dish.id.in_(dish_ids)))).all())
            dishes_by_id = {d.id: d for d in dishes}

        item_responses: list[CartItemResponse] = []
        subtotal = 0
        total_items = 0

        for item in sorted(cart.items, key=lambda x: x.dish_id):
            dish = dishes_by_id.get(item.dish_id)
            if dish is None:
                continue
            line_total = dish.price * item.quantity
            subtotal += line_total
            total_items += item.quantity
            item_responses.append(
                CartItemResponse(
                    dish_id=dish.id,
                    dish_name=dish.name,
                    veg_type=dish.veg_type,
                    jain_friendly=dish.jain_friendly,
                    allergens=list(dish.allergens or []),
                    unit_price=dish.price,
                    quantity=item.quantity,
                    line_total=line_total,
                )
            )

        return CartResponse(
            id=cart.id,
            user_id=cart.user_id,
            restaurant_id=cart.restaurant_id,
            restaurant_name=restaurant_name,
            version=cart.version,
            items=item_responses,
            total_items=total_items,
            subtotal=subtotal,
        )

    @staticmethod
    async def get_cart(db: AsyncSession, user_id: str) -> CartResponse:
        """Return the user's active cart with dynamically calculated totals."""
        cart = await CartService._get_or_create_cart_orm(db, user_id)
        await db.commit()
        return await CartService._build_cart_response(db, cart)

    @staticmethod
    async def add_to_cart(
        db: AsyncSession,
        user_id: str,
        dish_id: str,
        quantity: int,
    ) -> CartResponse:
        """Add a dish to the user's cart, enforcing open-restaurant and single-restaurant rules."""
        dish = await db.get(Dish, dish_id)
        if dish is None:
            raise NotFoundError(f"Dish '{dish_id}' not found", code="dish_not_found")

        restaurant = await db.get(Restaurant, dish.restaurant_id)
        if restaurant is None:
            raise NotFoundError("Restaurant not found", code="restaurant_not_found")
        if not restaurant.is_open:
            raise PolicyViolationError(
                f"Restaurant '{restaurant.name}' is currently closed",
                code="restaurant_closed",
            )

        cart = await CartService._get_or_create_cart_orm(db, user_id)

        if cart.items and cart.restaurant_id and cart.restaurant_id != dish.restaurant_id:
            raise ConflictError(
                "Cart already contains items from another restaurant. Clear cart first.",
                code="different_restaurant",
            )

        cart.restaurant_id = dish.restaurant_id
        existing_item = next((i for i in cart.items if i.dish_id == dish_id), None)
        if existing_item is not None:
            existing_item.quantity += quantity
        else:
            new_item = CartItem(cart_id=cart.id, dish_id=dish_id, quantity=quantity)
            db.add(new_item)
            cart.items.append(new_item)

        cart.version += 1
        await db.commit()
        await db.refresh(cart, attribute_names=["items"])
        return await CartService._build_cart_response(db, cart)

    @staticmethod
    async def update_item_quantity(
        db: AsyncSession,
        user_id: str,
        dish_id: str,
        quantity: int,
    ) -> CartResponse:
        """Update item quantity; quantity=0 removes the item from the cart."""
        cart = await CartService._get_or_create_cart_orm(db, user_id)
        existing_item = next((i for i in cart.items if i.dish_id == dish_id), None)
        if existing_item is None:
            raise NotFoundError(f"Dish '{dish_id}' is not in cart", code="cart_item_not_found")

        if quantity == 0:
            cart.items.remove(existing_item)
            await db.delete(existing_item)
            if not cart.items:
                cart.restaurant_id = None
        else:
            existing_item.quantity = quantity

        cart.version += 1
        await db.commit()
        await db.refresh(cart, attribute_names=["items"])
        return await CartService._build_cart_response(db, cart)

    @staticmethod
    async def clear_cart(db: AsyncSession, user_id: str) -> CartResponse:
        """Remove all items from the user's cart."""
        cart = await CartService._get_or_create_cart_orm(db, user_id)
        for item in list(cart.items):
            await db.delete(item)
        cart.items.clear()
        cart.restaurant_id = None
        cart.version += 1
        await db.commit()
        return await CartService._build_cart_response(db, cart)

