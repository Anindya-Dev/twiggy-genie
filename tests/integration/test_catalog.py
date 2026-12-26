"""Sprint 2 integration tests for restaurant and menu catalog endpoints."""

from pathlib import Path

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import seed_catalog


async def test_search_restaurants_by_city_and_open_status(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """GET /api/v1/restaurants filters by city and is_open from live DB."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))

    resp = await client.get("/api/v1/restaurants", params={"city": "Bengaluru", "is_open": "true"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) > 0
    assert all(r["city"] == "Bengaluru" and r["is_open"] is True for r in data)
    assert all(r["estimated_travel_minutes"] >= 5 for r in data)


async def test_get_menu_r001_and_diet_allergen_filters(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """GET /api/v1/restaurants/R001/menu returns R001 dishes and applies safety filters."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))

    full_resp = await client.get("/api/v1/restaurants/R001/menu")
    assert full_resp.status_code == 200
    full_data = full_resp.json()
    assert full_data["restaurant"]["id"] == "R001"
    assert full_data["total_dishes"] == 25
    assert any(d["id"] == "D0001" and d["name"] == "Mysore Masala Dosa" for d in full_data["dishes"])

    # Veg filter must exclude nonveg/egg
    veg_resp = await client.get("/api/v1/restaurants/R001/menu", params={"diet": "veg"})
    assert veg_resp.status_code == 200
    assert all(d["veg_type"] == "veg" for d in veg_resp.json()["dishes"])

    # Jain filter must require veg + jain_friendly=True
    jain_resp = await client.get("/api/v1/restaurants/R001/menu", params={"diet": "jain"})
    assert jain_resp.status_code == 200
    assert all(
        d["veg_type"] == "veg" and d["jain_friendly"] is True
        for d in jain_resp.json()["dishes"]
    )

    # Eggetarian filter must allow veg and egg, never nonveg
    egg_resp = await client.get("/api/v1/restaurants/R001/menu", params={"diet": "eggetarian"})
    assert egg_resp.status_code == 200
    assert all(d["veg_type"] in {"veg", "egg"} for d in egg_resp.json()["dishes"])

    # Allergen exclusion must exclude D0003 (contains gluten, tree_nut)
    no_gluten_resp = await client.get(
        "/api/v1/restaurants/R001/menu",
        params=[("exclude_allergens", "gluten"), ("exclude_allergens", "tree_nut")],
    )
    assert no_gluten_resp.status_code == 200
    dish_ids = {d["id"] for d in no_gluten_resp.json()["dishes"]}
    assert "D0003" not in dish_ids


async def test_get_nonexistent_restaurant_returns_404(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Missing restaurant ID must return 404."""
    resp = await client.get("/api/v1/restaurants/R999")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "restaurant_not_found"

