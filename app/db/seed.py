"""Idempotent dataset seeder for Twiggy Genie."""

import asyncio
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.models.catalog import Dish, Restaurant

logger = get_logger(__name__)


async def seed_catalog(session: AsyncSession, dataset_dir: Path) -> tuple[int, int]:
    """Load restaurants.json and dishes.json into the database idempotently.

    Preserves exact dataset IDs (R001-R120, D0001-D3000) and skips already-seeded rows.
    Returns (restaurants_inserted, dishes_inserted).
    """
    restaurants_path = dataset_dir / "restaurants.json"
    dishes_path = dataset_dir / "dishes.json"

    if not restaurants_path.exists() or not dishes_path.exists():
        raise FileNotFoundError(f"Dataset files not found in {dataset_dir}")

    restaurants_data = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dishes_path.read_text(encoding="utf-8"))

    existing_r_ids = set((await session.scalars(select(Restaurant.id))).all())
    new_restaurants = [
        Restaurant(
            id=row["id"],
            name=row["name"],
            city=row["city"],
            cuisine=row["cuisine"],
            description=row["description"],
            lat=row["lat"],
            lng=row["lng"],
            rating=row["rating"],
            open_hours=row["open_hours"],
            is_open=row["is_open"],
            price_band=row["price_band"],
        )
        for row in restaurants_data
        if row["id"] not in existing_r_ids
    ]
    if new_restaurants:
        session.add_all(new_restaurants)
        await session.flush()

    existing_d_ids = set((await session.scalars(select(Dish.id))).all())
    new_dishes = [
        Dish(
            id=row["id"],
            restaurant_id=row["restaurant_id"],
            name=row["name"],
            veg_type=row["veg_type"],
            jain_friendly=row["jain_friendly"],
            spice_level=row["spice_level"],
            allergens=row.get("allergens", []),
            price=row["price"],
            prep_minutes=row["prep_minutes"],
            rating=row["rating"],
        )
        for row in dishes_data
        if row["id"] not in existing_d_ids
    ]
    if new_dishes:
        session.add_all(new_dishes)

    await session.commit()

    total_r = await session.scalar(select(func.count()).select_from(Restaurant))
    total_d = await session.scalar(select(func.count()).select_from(Dish))
    logger.info(
        "catalog_seeded",
        restaurants_inserted=len(new_restaurants),
        dishes_inserted=len(new_dishes),
        total_restaurants=total_r,
        total_dishes=total_d,
    )
    return len(new_restaurants), len(new_dishes)


async def main() -> None:
    """CLI entrypoint to seed the configured database."""
    settings = get_settings()
    async with AsyncSessionLocal() as session:
        await seed_catalog(session, settings.dataset_dir)


if __name__ == "__main__":
    asyncio.run(main())

