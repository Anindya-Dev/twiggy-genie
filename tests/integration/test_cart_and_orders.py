"""Sprint 2 integration tests for Cart, Order placement, and State Machine."""

from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import seed_catalog
from app.models.catalog import Dish, Restaurant


async def _get_auth_headers(client: AsyncClient, city: str = "Bengaluru") -> dict[str, str]:
    resp = await client.post("/api/eval/token", json={"diet": "nonveg", "city": city})
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_cart_dynamic_pricing_update_and_single_restaurant_rule(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Cart calculates totals dynamically, updates quantities, and blocks multi-restaurant carts."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    headers = await _get_auth_headers(client)

    # Add D0001 (price 343) x 2 => subtotal 686
    add_resp = await client.post(
        "/api/v1/cart/items",
        json={"dish_id": "D0001", "quantity": 2},
        headers=headers,
    )
    assert add_resp.status_code == 200
    cart = add_resp.json()
    assert cart["restaurant_id"] == "R001"
    assert cart["total_items"] == 2
    assert cart["subtotal"] == 686
    assert cart["version"] == 2

    # Update D0001 quantity to 3 => subtotal 1029
    patch_resp = await client.patch(
        "/api/v1/cart/items/D0001",
        json={"quantity": 3},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["subtotal"] == 1029

    # Adding dish from R002 (D0026) while R001 is in cart => 409 Conflict
    r002_dish = await db_session.scalar(select(Dish).where(Dish.restaurant_id == "R002"))
    assert r002_dish is not None
    conflict_resp = await client.post(
        "/api/v1/cart/items",
        json={"dish_id": r002_dish.id, "quantity": 1},
        headers=headers,
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["error"]["code"] == "different_restaurant"

    # Setting quantity=0 removes item and clears restaurant_id
    remove_resp = await client.patch(
        "/api/v1/cart/items/D0001",
        json={"quantity": 0},
        headers=headers,
    )
    assert remove_resp.status_code == 200
    assert remove_resp.json()["items"] == []
    assert remove_resp.json()["restaurant_id"] is None
    assert remove_resp.json()["subtotal"] == 0


async def test_closed_restaurant_cannot_accept_cart_items(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Adding a dish from a closed restaurant (is_open=False) must be rejected with 422."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    closed_rest = await db_session.scalar(select(Restaurant).where(Restaurant.is_open.is_(False)))
    assert closed_rest is not None
    closed_dish = await db_session.scalar(select(Dish).where(Dish.restaurant_id == closed_rest.id))
    assert closed_dish is not None

    headers = await _get_auth_headers(client, city=closed_rest.city)
    resp = await client.post(
        "/api/v1/cart/items",
        json={"dish_id": closed_dish.id, "quantity": 1},
        headers=headers,
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "restaurant_closed"


async def test_order_placement_idempotency_lifecycle_and_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Order placement snapshots items, supports idempotency, enforces state machine & ownership."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    headers_a = await _get_auth_headers(client)
    headers_b = await _get_auth_headers(client)

    await client.post("/api/v1/cart/items", json={"dish_id": "D0001", "quantity": 2}, headers=headers_a)

    confirm_resp = await client.post("/api/v1/orders/confirm", headers=headers_a)
    assert confirm_resp.status_code == 201
    confirmation_id = confirm_resp.json()["confirmation_id"]

    # Place order with idempotency key + confirmation_id
    order_resp = await client.post(
        "/api/v1/orders",
        json={"idempotency_key": "idem-key-001", "confirmation_id": confirmation_id},
        headers=headers_a,
    )
    assert order_resp.status_code == 201
    order = order_resp.json()
    assert order["status"] == "PLACED"
    assert order["total_amount"] == 686
    assert order["estimated_delivery_minutes"] >= 15
    assert len(order["items"]) == 1
    assert order["items"][0]["dish_name"] == "Mysore Masala Dosa"
    assert order["items"][0]["unit_price"] == 343

    # Cart is now empty
    cart_after = (await client.get("/api/v1/cart", headers=headers_a)).json()
    assert cart_after["items"] == []

    # Idempotent replay returns exact same order
    replay_resp = await client.post(
        "/api/v1/orders",
        json={"idempotency_key": "idem-key-001", "confirmation_id": confirmation_id},
        headers=headers_a,
    )
    assert replay_resp.status_code == 201
    assert replay_resp.json()["id"] == order["id"]

    # Cross-user access prevention
    cross_get = await client.get(f"/api/v1/orders/{order['id']}", headers=headers_b)
    assert cross_get.status_code == 403

    # Deterministic state machine transitions: PLACED -> CONFIRMED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    for expected in ("CONFIRMED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"):
        adv = await client.post(f"/api/v1/orders/{order['id']}/advance", headers=headers_a)
        assert adv.status_code == 200
        assert adv.json()["status"] == expected

    # Cannot transition out of DELIVERED (or cancel)
    illegal = await client.post(
        f"/api/v1/orders/{order['id']}/advance",
        json={"target_status": "CANCELLED"},
        headers=headers_a,
    )
    assert illegal.status_code == 409
    assert illegal.json()["error"]["code"] == "invalid_state_transition"



async def test_manual_order_advance_blocked_in_production(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
) -> None:
    """Manual POST /orders/{id}/advance must return 403 when ENVIRONMENT=production."""
    from app.core.config import get_settings

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "x9K!mP2#qR7vL4@nZ8wT5^yB3*cF6&jH1")
    get_settings.cache_clear()
    try:
        await seed_catalog(db_session, Path("twiggy_genie_v1"))
        token_resp = await client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": [], "city": "Bengaluru"},
        )
        headers = {"Authorization": f"Bearer {token_resp.json()['access_token']}"}
        await client.post("/api/v1/cart/items", json={"dish_id": "D0018", "quantity": 1}, headers=headers)
        conf_id = (await client.post("/api/v1/orders/confirm", headers=headers)).json()["confirmation_id"]
        order_id = (
            await client.post(
                "/api/v1/orders",
                json={"idempotency_key": "prod-block-1", "confirmation_id": conf_id},
                headers=headers,
            )
        ).json()["id"]

        health = await client.get("/health")
        assert health.status_code == 200
        assert health.json()["environment"] == "production"

        adv = await client.post(f"/api/v1/orders/{order_id}/advance", headers=headers)
        assert adv.status_code == 403
    finally:
        get_settings.cache_clear()
