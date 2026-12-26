"""Sprint 1 foundation integration tests."""

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import seed_catalog
from app.models.catalog import Dish, Restaurant


async def test_health_endpoint_returns_healthy_and_db_connected(client: AsyncClient) -> None:
    """GET /health should verify live database connectivity."""
    response = await client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["database"] == "connected"
    assert "version" in payload


async def test_seed_catalog_loads_exact_counts_and_ids(db_session: AsyncSession) -> None:
    """Seeder must load all 120 restaurants and 3000 dishes preserving dataset IDs."""
    r_inserted, d_inserted = await seed_catalog(db_session, Path("twiggy_genie_v1"))
    assert r_inserted == 120
    assert d_inserted == 3000

    r_count = await db_session.scalar(select(func.count()).select_from(Restaurant))
    d_count = await db_session.scalar(select(func.count()).select_from(Dish))
    assert r_count == 120
    assert d_count == 3000

    r001 = await db_session.get(Restaurant, "R001")
    assert r001 is not None
    assert r001.name == "Chaat Hub 1"
    assert r001.city == "Bengaluru"

    d0001 = await db_session.get(Dish, "D0001")
    assert d0001 is not None
    assert d0001.name == "Mysore Masala Dosa"
    assert d0001.restaurant_id == "R001"


async def test_seed_catalog_is_idempotent(db_session: AsyncSession) -> None:
    """Running seed_catalog twice should not duplicate rows or fail."""
    first = await seed_catalog(db_session, Path("twiggy_genie_v1"))
    second = await seed_catalog(db_session, Path("twiggy_genie_v1"))
    assert first == (120, 3000)
    assert second == (0, 0)


async def test_database_constraints_reject_invalid_dish(db_session: AsyncSession) -> None:
    """Database CHECK and FK constraints must reject invalid dish data."""
    restaurant = Restaurant(
        id="R999",
        name="Test Kitchen",
        city="Bengaluru",
        cuisine="South Indian",
        description="Test",
        lat=12.97,
        lng=77.59,
        rating=4.5,
        open_hours="10:00-22:00",
        is_open=True,
        price_band=2,
    )
    db_session.add(restaurant)
    await db_session.flush()

    invalid_dish = Dish(
        id="D9999",
        restaurant_id="R999",
        name="Invalid Price Dish",
        veg_type="veg",
        jain_friendly=True,
        spice_level=2,
        allergens=[],
        price=-10,
        prep_minutes=15,
        rating=4.0,
    )
    db_session.add(invalid_dish)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

