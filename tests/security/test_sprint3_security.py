"""Sprint 3 security tests: policy enforcement, confirmation integrity, and concurrency."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import seed_catalog
from app.models.commerce import OrderConfirmation


async def _eval_headers(
    client: AsyncClient,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    budget: int | None = None,
    city: str = "Bengaluru",
) -> dict[str, str]:
    payload: dict = {"diet": diet, "allergens": allergens or [], "city": city}
    if budget is not None:
        payload["budget"] = budget
    resp = await client.post("/api/eval/token", json=payload)
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_dietary_and_allergen_policies_enforced_at_backend(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Backend must block dishes violating user's diet (veg/jain) or allergen restrictions."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))

    # Veg user cannot add D0002 (Chettinad Chicken, nonveg)
    veg_headers = await _eval_headers(client, diet="veg")
    nonveg_resp = await client.post(
        "/api/v1/cart/items",
        json={"dish_id": "D0002", "quantity": 1},
        headers=veg_headers,
    )
    assert nonveg_resp.status_code == 422
    assert nonveg_resp.json()["error"]["code"] == "dietary_violation"

    # Jain user cannot add D0001 (Mysore Masala Dosa, jain_friendly=False)
    jain_headers = await _eval_headers(client, diet="jain")
    jain_resp = await client.post(
        "/api/v1/cart/items",
        json={"dish_id": "D0001", "quantity": 1},
        headers=jain_headers,
    )
    assert jain_resp.status_code == 422
    assert jain_resp.json()["error"]["code"] == "dietary_violation"

    # User with gluten allergen cannot add D0003 (Rava Upma, allergens=["gluten", "tree_nut"])
    gluten_headers = await _eval_headers(client, diet="veg", allergens=["gluten"])
    allergen_resp = await client.post(
        "/api/v1/cart/items",
        json={"dish_id": "D0003", "quantity": 1},
        headers=gluten_headers,
    )
    assert allergen_resp.status_code == 422
    assert allergen_resp.json()["error"]["code"] == "allergen_violation"


async def test_budget_policy_enforced_on_cart(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Adding or updating items beyond user's budget must fail with 422 budget_exceeded."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    headers = await _eval_headers(client, diet="veg", budget=400)

    # 1x D0001 (343) <= 400 succeeds
    ok = await client.post(
        "/api/v1/cart/items",
        json={"dish_id": "D0001", "quantity": 1},
        headers=headers,
    )
    assert ok.status_code == 200

    # Updating to 2x D0001 (686) > 400 fails
    over = await client.patch(
        "/api/v1/cart/items/D0001",
        json={"quantity": 2},
        headers=headers,
    )
    assert over.status_code == 422
    assert over.json()["error"]["code"] == "budget_exceeded"


async def test_confirmation_single_use_expiration_tamper_and_cross_user(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Confirmations must be single-use, user-isolated, snapshot-bound, and expiring."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    headers_a = await _eval_headers(client, diet="veg")
    headers_b = await _eval_headers(client, diet="veg")

    await client.post("/api/v1/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers_a)
    await client.post("/api/v1/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers_b)

    conf_a = (await client.post("/api/v1/orders/confirm", headers=headers_a)).json()["confirmation_id"]

    # Cross-user confirmation attempt -> 403
    cross = await client.post(
        "/api/v1/orders",
        json={"idempotency_key": "cross-1", "confirmation_id": conf_a},
        headers=headers_b,
    )
    assert cross.status_code == 403

    # Modify cart after confirmation -> 422 confirmation_mismatch
    await client.patch("/api/v1/cart/items/D0001", json={"quantity": 2}, headers=headers_a)
    mismatch = await client.post(
        "/api/v1/orders",
        json={"idempotency_key": "mismatch-1", "confirmation_id": conf_a},
        headers=headers_a,
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "confirmation_mismatch"

    # Re-confirm and place order -> 201
    conf_a2 = (await client.post("/api/v1/orders/confirm", headers=headers_a)).json()["confirmation_id"]
    placed = await client.post(
        "/api/v1/orders",
        json={"idempotency_key": "valid-1", "confirmation_id": conf_a2},
        headers=headers_a,
    )
    assert placed.status_code == 201

    # Re-using consumed confirmation_id with new cart & new idempotency key -> 409
    await client.post("/api/v1/cart/items", json={"dish_id": "D0001", "quantity": 2}, headers=headers_a)
    reuse = await client.post(
        "/api/v1/orders",
        json={"idempotency_key": "reuse-1", "confirmation_id": conf_a2},
        headers=headers_a,
    )
    assert reuse.status_code == 409
    assert reuse.json()["error"]["code"] == "confirmation_already_used"

    # Expired confirmation -> 422 confirmation_expired
    conf_exp = (await client.post("/api/v1/orders/confirm", headers=headers_a)).json()["confirmation_id"]
    conf_row = await db_session.get(OrderConfirmation, conf_exp)
    assert conf_row is not None
    conf_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()

    expired_resp = await client.post(
        "/api/v1/orders",
        json={"idempotency_key": "exp-1", "confirmation_id": conf_exp},
        headers=headers_a,
    )
    assert expired_resp.status_code == 422
    assert expired_resp.json()["error"]["code"] == "confirmation_expired"


async def test_high_value_order_requires_explicit_reconfirmation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Orders above ₹2000 must require high_value_confirmed=True."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    headers = await _eval_headers(client, diet="veg")

    # 6 x 343 = 2058 (> 2000 threshold)
    await client.post("/api/v1/cart/items", json={"dish_id": "D0001", "quantity": 6}, headers=headers)
    conf = (await client.post("/api/v1/orders/confirm", headers=headers)).json()
    assert conf["total_amount"] == 2058
    assert conf["requires_high_value_reconfirm"] is True

    # Without high_value_confirmed=True -> 422
    blocked = await client.post(
        "/api/v1/orders",
        json={
            "idempotency_key": "hv-1",
            "confirmation_id": conf["confirmation_id"],
            "high_value_confirmed": False,
        },
        headers=headers,
    )
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "high_value_confirmation_required"

    # With high_value_confirmed=True -> 201
    allowed = await client.post(
        "/api/v1/orders",
        json={
            "idempotency_key": "hv-2",
            "confirmation_id": conf["confirmation_id"],
            "high_value_confirmed": True,
        },
        headers=headers,
    )
    assert allowed.status_code == 201


async def test_optimistic_concurrency_rejects_stale_cart_version(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Stale expected_version on cart mutation must return 409 cart_version_conflict."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    headers = await _eval_headers(client, diet="veg")

    first = (
        await client.post(
            "/api/v1/cart/items",
            json={"dish_id": "D0001", "quantity": 1},
            headers=headers,
        )
    ).json()
    stale_version = first["version"]

    # Concurrent update advances version
    second = await client.patch(
        "/api/v1/cart/items/D0001",
        json={"quantity": 2, "expected_version": stale_version},
        headers=headers,
    )
    assert second.status_code == 200
    assert second.json()["version"] == stale_version + 1

    # Stale request using old version fails with 409
    stale = await client.patch(
        "/api/v1/cart/items/D0001",
        json={"quantity": 3, "expected_version": stale_version},
        headers=headers,
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "cart_version_conflict"


async def test_budget_enforced_at_checkout_even_if_lowered_after_cart_add(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Checkout must re-validate user.budget even if budget was lowered after cart add."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    resp = await client.post(
        "/api/eval/token",
        json={"diet": "veg", "city": "Bengaluru", "budget": 500},
    )
    user_id = resp.json()["user"]["id"]
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    await client.post("/api/v1/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
    conf_id = (await client.post("/api/v1/orders/confirm", headers=headers)).json()["confirmation_id"]

    # Lower user's budget below cart total (343) before checkout
    from app.models.user import User

    user = await db_session.get(User, user_id)
    assert user is not None
    user.budget = 200
    await db_session.commit()

    blocked = await client.post(
        "/api/v1/orders",
        json={"idempotency_key": "budget-checkout-1", "confirmation_id": conf_id},
        headers=headers,
    )
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "budget_exceeded"


async def test_confirmation_rolls_back_when_order_creation_fails(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
) -> None:
    """If order creation fails after consume_confirmation, is_used must roll back to False."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    headers = await _eval_headers(client, diet="veg")

    await client.post("/api/v1/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
    conf_id = (await client.post("/api/v1/orders/confirm", headers=headers)).json()["confirmation_id"]

    # Simulate a DB failure right before commit inside OrderService.place_order
    original_commit = db_session.commit

    async def _failing_commit():
        raise RuntimeError("Simulated DB commit failure")

    monkeypatch.setattr(db_session, "commit", _failing_commit)
    try:
        import pytest

        with pytest.raises(RuntimeError, match="Simulated DB commit failure"):
            await client.post(
                "/api/v1/orders",
                json={"idempotency_key": "rollback-1", "confirmation_id": conf_id},
                headers=headers,
            )
    finally:
        monkeypatch.setattr(db_session, "commit", original_commit)
        await db_session.rollback()

    conf_row = await db_session.get(OrderConfirmation, conf_id)
    assert conf_row is not None
    assert conf_row.is_used is False

