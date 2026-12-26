"""Catalog search, menu retrieval, and dietary/allergen/ETA filtering service."""

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.catalog import Dish, Restaurant
from app.models.user import User
from app.schemas.auth import ALLOWED_DISH_VEG_TYPES_BY_DIET, normalize_diet
from app.schemas.catalog import DishResponse, MenuResponse, RestaurantResponse
from app.services.eta_service import (
    estimate_delivery_eta,
    estimate_travel_minutes,
    resolve_user_coords,
)


def _normalize_allergen_set(allergens: list[str] | None) -> set[str]:
    if not allergens:
        return set()
    return {a.strip().lower() for a in allergens if a.strip()}


def _dish_matches_filters(
    dish: Dish,
    allowed_veg_types: frozenset[str] | None,
    require_jain: bool,
    excluded_allergens: set[str],
    max_spice_level: int | None,
    max_price: int | None,
) -> bool:
    if allowed_veg_types is not None and dish.veg_type not in allowed_veg_types:
        return False
    if require_jain and not dish.jain_friendly:
        return False
    if excluded_allergens:
        dish_allergens = {a.strip().lower() for a in (dish.allergens or [])}
        if dish_allergens & excluded_allergens:
            return False
    if max_spice_level is not None and dish.spice_level > max_spice_level:
        return False
    if max_price is not None and dish.price > max_price:
        return False
    return True


class CatalogService:
    """Service layer for querying restaurants, menus, and dishes."""

    @staticmethod
    async def search_restaurants(
        db: AsyncSession,
        user: User | None = None,
        city: str | None = None,
        cuisine: str | None = None,
        query: str | None = None,
        is_open: bool | None = None,
        price_band: int | None = None,
        min_rating: float | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[RestaurantResponse]:
        """Search restaurants using parameterized SQLAlchemy filters."""
        stmt = select(Restaurant)

        if city:
            stmt = stmt.where(Restaurant.city.ilike(city.strip()))
        if cuisine:
            stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
        if query:
            pattern = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    Restaurant.name.ilike(pattern),
                    Restaurant.cuisine.ilike(pattern),
                    Restaurant.description.ilike(pattern),
                )
            )
        if is_open is not None:
            stmt = stmt.where(Restaurant.is_open.is_(is_open))
        if price_band is not None:
            stmt = stmt.where(Restaurant.price_band == price_band)
        if min_rating is not None:
            stmt = stmt.where(Restaurant.rating >= min_rating)

        stmt = stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc()).limit(limit).offset(offset)
        restaurants = list((await db.scalars(stmt)).all())

        results: list[RestaurantResponse] = []
        for r in restaurants:
            u_lat, u_lng = resolve_user_coords(
                city=user.city if user else r.city,
                user_lat=user.lat if user else None,
                user_lng=user.lng if user else None,
                fallback_lat=r.lat,
                fallback_lng=r.lng,
            )
            travel = estimate_travel_minutes(r.lat, r.lng, u_lat, u_lng)
            item = RestaurantResponse.model_validate(r)
            item.estimated_travel_minutes = travel
            results.append(item)
        return results

    @staticmethod
    async def get_restaurant(
        db: AsyncSession,
        restaurant_id: str,
        user: User | None = None,
    ) -> RestaurantResponse:
        """Fetch a single restaurant by ID or raise NotFoundError."""
        restaurant = await db.get(Restaurant, restaurant_id)
        if restaurant is None:
            raise NotFoundError(f"Restaurant '{restaurant_id}' not found", code="restaurant_not_found")

        u_lat, u_lng = resolve_user_coords(
            city=user.city if user else restaurant.city,
            user_lat=user.lat if user else None,
            user_lng=user.lng if user else None,
            fallback_lat=restaurant.lat,
            fallback_lng=restaurant.lng,
        )
        resp = RestaurantResponse.model_validate(restaurant)
        resp.estimated_travel_minutes = estimate_travel_minutes(
            restaurant.lat, restaurant.lng, u_lat, u_lng
        )
        return resp

    @staticmethod
    async def get_menu(
        db: AsyncSession,
        restaurant_id: str,
        user: User | None = None,
        diet: str | None = None,
        exclude_allergens: list[str] | None = None,
        max_spice_level: int | None = None,
        max_price: int | None = None,
        max_eta_minutes: int | None = None,
        query: str | None = None,
    ) -> MenuResponse:
        """Fetch a restaurant's menu with optional dietary, allergen, price, and ETA filters."""
        restaurant_orm = await db.get(Restaurant, restaurant_id)
        if restaurant_orm is None:
            raise NotFoundError(f"Restaurant '{restaurant_id}' not found", code="restaurant_not_found")

        u_lat, u_lng = resolve_user_coords(
            city=user.city if user else restaurant_orm.city,
            user_lat=user.lat if user else None,
            user_lng=user.lng if user else None,
            fallback_lat=restaurant_orm.lat,
            fallback_lng=restaurant_orm.lng,
        )

        stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
        if query:
            stmt = stmt.where(Dish.name.ilike(f"%{query.strip()}%"))
        stmt = stmt.order_by(Dish.rating.desc(), Dish.id.asc())
        dishes = list((await db.scalars(stmt)).all())

        allowed_veg_types: frozenset[str] | None = None
        require_jain = False
        if diet:
            canonical = normalize_diet(diet)
            allowed_veg_types = ALLOWED_DISH_VEG_TYPES_BY_DIET[canonical]
            require_jain = canonical == "jain"

        excluded = _normalize_allergen_set(exclude_allergens)
        filtered_dishes: list[DishResponse] = []
        for d in dishes:
            if not _dish_matches_filters(
                d, allowed_veg_types, require_jain, excluded, max_spice_level, max_price
            ):
                continue
            eta = estimate_delivery_eta(d.prep_minutes, restaurant_orm.lat, restaurant_orm.lng, u_lat, u_lng)
            if max_eta_minutes is not None and eta > max_eta_minutes:
                continue
            dish_resp = DishResponse.model_validate(d)
            dish_resp.estimated_delivery_minutes = eta
            filtered_dishes.append(dish_resp)

        rest_resp = RestaurantResponse.model_validate(restaurant_orm)
        rest_resp.estimated_travel_minutes = estimate_travel_minutes(
            restaurant_orm.lat, restaurant_orm.lng, u_lat, u_lng
        )
        return MenuResponse(
            restaurant=rest_resp,
            dishes=filtered_dishes,
            total_dishes=len(filtered_dishes),
        )

