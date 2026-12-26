"""Pydantic schemas for restaurant and dish catalog endpoints."""

from pydantic import BaseModel, ConfigDict


class RestaurantResponse(BaseModel):
    """Public restaurant catalog representation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    estimated_travel_minutes: int | None = None


class DishResponse(BaseModel):
    """Public dish catalog representation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    estimated_delivery_minutes: int | None = None


class MenuResponse(BaseModel):
    """Restaurant details alongside its filtered menu dishes."""

    restaurant: RestaurantResponse
    dishes: list[DishResponse]
    total_dishes: int

