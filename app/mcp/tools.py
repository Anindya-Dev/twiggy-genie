"""MCP tool definitions and dispatcher backed directly by app/services/."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.sanitizer import sanitize_untrusted_text
from app.models.user import User
from app.services.cart_service import CartService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_restaurants",
        "description": "Search restaurants by city, cuisine, query, open status, price band, or rating.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "city": {"type": "string"},
                "cuisine": {"type": "string"},
                "query": {"type": "string"},
                "is_open": {"type": "boolean"},
                "price_band": {"type": "integer", "minimum": 1, "maximum": 4},
                "min_rating": {"type": "number", "minimum": 0, "maximum": 5},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
            },
        },
    },
    {
        "name": "get_menu",
        "description": "Get a restaurant's menu filtered by user diet, allergens, spice, price, or ETA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "restaurant_id": {"type": "string"},
                "diet": {"type": "string", "enum": ["veg", "jain", "eggetarian", "nonveg"]},
                "exclude_allergens": {"type": "array", "items": {"type": "string"}},
                "max_spice_level": {"type": "integer", "minimum": 0, "maximum": 5},
                "max_price": {"type": "integer", "minimum": 1},
                "max_eta_minutes": {"type": "integer", "minimum": 1},
                "query": {"type": "string"},
            },
            "required": ["restaurant_id"],
        },
    },
    {
        "name": "add_to_cart",
        "description": "Add a dish to the authenticated user's cart (enforces diet, allergen, budget).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dish_id": {"type": "string"},
                "quantity": {"type": "integer", "minimum": 1, "maximum": 50, "default": 1},
                "expected_version": {"type": "integer", "minimum": 1},
            },
            "required": ["dish_id"],
        },
    },
    {
        "name": "view_cart",
        "description": "View the authenticated user's current shopping cart and dynamic totals.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "preview_order",
        "description": "Validate cart policies, calculate total, and mint a single-use expiring confirmation_id.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "place_order",
        "description": "Place an order using a valid confirmation_id from preview_order and an idempotency_key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "idempotency_key": {"type": "string"},
                "confirmation_id": {"type": "string"},
                "high_value_confirmed": {"type": "boolean", "default": False},
            },
            "required": ["idempotency_key", "confirmation_id"],
        },
    },
    {
        "name": "track_order",
        "description": "Track an order's current status and details (read-only).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "cancel_order",
        "description": "Cancel an order if it is still in PLACED or CONFIRMED state.",
        "inputSchema": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
    {
        "name": "update_cart_item",
        "description": "Update quantity of a dish in the cart (0 removes it).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dish_id": {"type": "string"},
                "quantity": {"type": "integer", "minimum": 0, "maximum": 50},
                "expected_version": {"type": "integer", "minimum": 1},
            },
            "required": ["dish_id", "quantity"],
        },
    },
    {
        "name": "clear_cart",
        "description": "Clear all items from the authenticated user's cart.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _sanitize_restaurant_dict(data: dict[str, Any]) -> dict[str, Any]:
    if "description" in data and isinstance(data["description"], str):
        data["description"] = sanitize_untrusted_text(data["description"])
    return data


async def execute_mcp_tool(
    name: str,
    arguments: dict[str, Any],
    db: AsyncSession,
    user: User,
) -> dict[str, Any]:
    """Dispatch an MCP tool call to the shared business service layer."""
    if name == "search_restaurants":
        restaurants = await CatalogService.search_restaurants(
            db=db,
            user=user,
            city=arguments.get("city") or user.city,
            cuisine=arguments.get("cuisine"),
            query=arguments.get("query"),
            is_open=arguments.get("is_open"),
            price_band=arguments.get("price_band"),
            min_rating=arguments.get("min_rating"),
            limit=arguments.get("limit", 20),
        )
        return {
            "restaurants": [
                _sanitize_restaurant_dict(r.model_dump(mode="json")) for r in restaurants
            ]
        }

    if name == "get_menu":
        menu = await CatalogService.get_menu(
            db=db,
            restaurant_id=arguments["restaurant_id"],
            user=user,
            diet=arguments.get("diet") or user.diet,
            exclude_allergens=arguments.get("exclude_allergens") or user.allergens,
            max_spice_level=arguments.get("max_spice_level"),
            max_price=arguments.get("max_price"),
            max_eta_minutes=arguments.get("max_eta_minutes"),
            query=arguments.get("query"),
        )
        dumped = menu.model_dump(mode="json")
        dumped["restaurant"] = _sanitize_restaurant_dict(dumped["restaurant"])
        return dumped

    if name in {"view_cart", "get_cart"}:
        return (await CartService.get_cart(db=db, user_id=user.id)).model_dump(mode="json")

    if name == "add_to_cart":
        cart = await CartService.add_to_cart(
            db=db,
            user=user,
            dish_id=arguments["dish_id"],
            quantity=arguments.get("quantity", 1),
            expected_version=arguments.get("expected_version"),
        )
        return cart.model_dump(mode="json")

    if name == "update_cart_item":
        cart = await CartService.update_item_quantity(
            db=db,
            user=user,
            dish_id=arguments["dish_id"],
            quantity=arguments["quantity"],
            expected_version=arguments.get("expected_version"),
        )
        return cart.model_dump(mode="json")

    if name == "clear_cart":
        return (await CartService.clear_cart(db=db, user_id=user.id)).model_dump(mode="json")

    if name in {"preview_order", "confirm_order"}:
        return (await OrderService.confirm_order(db=db, user=user)).model_dump(mode="json")

    if name == "place_order":
        if "confirmation_id" not in arguments or not arguments["confirmation_id"]:
            raise ValueError("confirmation_id from preview_order is required")
        order = await OrderService.place_order(
            db=db,
            user=user,
            idempotency_key=arguments["idempotency_key"],
            confirmation_id=arguments["confirmation_id"],
            high_value_confirmed=arguments.get("high_value_confirmed", False),
        )
        return order.model_dump(mode="json")

    if name in {"track_order", "get_order"}:
        order = await OrderService.get_order(
            db=db, user_id=user.id, order_id=arguments["order_id"]
        )
        return order.model_dump(mode="json")

    if name == "cancel_order":
        order = await OrderService.advance_order_status(
            db=db,
            user_id=user.id,
            order_id=arguments["order_id"],
            target_status="CANCELLED",
        )
        return order.model_dump(mode="json")

    if name == "advance_order":
        order = await OrderService.advance_order_status(
            db=db,
            user_id=user.id,
            order_id=arguments["order_id"],
            target_status=arguments.get("target_status"),
        )
        return order.model_dump(mode="json")

    raise ValueError(f"Unknown MCP tool: {name}")
