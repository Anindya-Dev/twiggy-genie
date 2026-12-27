"""Tests for POST /api/eval/token competition contract and diet normalization."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.models.user import User
from app.schemas.auth import ALLOWED_DISH_VEG_TYPES_BY_DIET


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
async def test_eval_token_supports_exact_competition_diets_and_persists_profile(
    client: AsyncClient,
    db_session: AsyncSession,
    diet: str,
) -> None:
    """POST /api/eval/token must accept veg, jain, eggetarian, nonveg and persist profile."""
    payload = {
        "diet": diet,
        "allergens": ["peanut", "shellfish"],
        "city": "Hyderabad",
        "address": "Road No 12, Banjara Hills",
        "budget": 750,
    }
    response = await client.post("/api/eval/token", json=payload)
    assert response.status_code == 201
    data = response.json()

    assert data["token_type"] == "bearer"
    assert data["token"] == data["access_token"]
    token = data["token"]
    user_data = data["user"]

    decoded = decode_access_token(token)
    assert decoded["sub"] == user_data["id"]

    assert user_data["diet"] == diet
    assert user_data["allergens"] == ["peanut", "shellfish"]
    assert user_data["city"] == "Hyderabad"
    assert user_data["address"] == "Road No 12, Banjara Hills"
    assert user_data["budget"] == 750

    db_user = await db_session.get(User, user_data["id"])
    assert db_user is not None
    assert db_user.diet == diet
    assert db_user.address == "Road No 12, Banjara Hills"
    assert db_user.budget == 750

    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == user_data["id"]
    assert me_resp.json()["diet"] == diet


async def test_diet_boundary_normalization_and_dish_mapping(client: AsyncClient) -> None:
    """Dataset alias 'egg' normalizes to 'eggetarian'; invalid diets are rejected."""
    egg_resp = await client.post(
        "/api/eval/token",
        json={"diet": "egg", "city": "Bengaluru"},
    )
    assert egg_resp.status_code == 201
    assert egg_resp.json()["user"]["diet"] == "eggetarian"

    assert ALLOWED_DISH_VEG_TYPES_BY_DIET["eggetarian"] == frozenset({"veg", "egg"})
    assert "nonveg" not in ALLOWED_DISH_VEG_TYPES_BY_DIET["eggetarian"]

    bad_resp = await client.post(
        "/api/eval/token",
        json={"diet": "carnivore", "city": "Bengaluru"},
    )
    assert bad_resp.status_code == 422


async def test_eval_token_available_in_production_unless_explicitly_disabled(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Eval endpoint must stay available in deployed evaluation (ENVIRONMENT=production)."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("ENABLE_EVAL_ENDPOINT", "true")
    get_settings.cache_clear()
    try:
        prod_resp = await client.post(
            "/api/eval/token",
            json={"diet": "eggetarian", "city": "Mumbai"},
        )
        assert prod_resp.status_code == 201

        monkeypatch.setenv("ENABLE_EVAL_ENDPOINT", "false")
        get_settings.cache_clear()
        disabled_resp = await client.post(
            "/api/eval/token",
            json={"diet": "veg", "city": "Mumbai"},
        )
        assert disabled_resp.status_code == 403
    finally:
        get_settings.cache_clear()


async def test_eval_token_creates_fresh_user_every_call(client: AsyncClient) -> None:
    """Consecutive calls to POST /api/eval/token must provision distinct users."""
    first = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()
    second = (await client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})).json()

    assert first["user"]["id"] != second["user"]["id"]
    assert first["user"]["email"] != second["user"]["email"]
