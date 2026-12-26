"""Restaurant and menu catalog endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_optional_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.catalog import MenuResponse, RestaurantResponse
from app.services.catalog_service import CatalogService

catalog_router = APIRouter(prefix="/api/v1/restaurants", tags=["catalog"])


@catalog_router.get("", response_model=list[RestaurantResponse])
async def search_restaurants(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    query: str | None = Query(default=None),
    is_open: bool | None = Query(default=None),
    price_band: int | None = Query(default=None, ge=1, le=4),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    limit: int = Query(default=20, ge=1, le=120),
    offset: int = Query(default=0, ge=0),
    current_user: User | None = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RestaurantResponse]:
    """Search restaurants dynamically from the database."""
    return await CatalogService.search_restaurants(
        db=db,
        user=current_user,
        city=city,
        cuisine=cuisine,
        query=query,
        is_open=is_open,
        price_band=price_band,
        min_rating=min_rating,
        limit=limit,
        offset=offset,
    )


@catalog_router.get("/{restaurant_id}", response_model=RestaurantResponse)
async def get_restaurant(
    restaurant_id: str,
    current_user: User | None = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
) -> RestaurantResponse:
    """Fetch a single restaurant by ID."""
    return await CatalogService.get_restaurant(
        db=db,
        restaurant_id=restaurant_id,
        user=current_user,
    )


@catalog_router.get("/{restaurant_id}/menu", response_model=MenuResponse)
async def get_menu(
    restaurant_id: str,
    diet: str | None = Query(default=None),
    exclude_allergens: list[str] | None = Query(default=None),
    max_spice_level: int | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, gt=0),
    max_eta_minutes: int | None = Query(default=None, gt=0),
    query: str | None = Query(default=None),
    current_user: User | None = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
) -> MenuResponse:
    """Fetch a restaurant's menu with optional dietary, allergen, price, and ETA filters."""
    return await CatalogService.get_menu(
        db=db,
        restaurant_id=restaurant_id,
        user=current_user,
        diet=diet,
        exclude_allergens=exclude_allergens,
        max_spice_level=max_spice_level,
        max_price=max_price,
        max_eta_minutes=max_eta_minutes,
        query=query,
    )

