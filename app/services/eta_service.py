"""Dynamic delivery ETA calculation using Haversine distance."""

import math

CITY_CENTER_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}

EARTH_RADIUS_KM = 6371.0
AVERAGE_COURIER_SPEED_KMPH = 22.0
DISPATCH_BUFFER_MINUTES = 5


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return EARTH_RADIUS_KM * c


def resolve_user_coords(
    city: str,
    user_lat: float | None,
    user_lng: float | None,
    fallback_lat: float,
    fallback_lng: float,
) -> tuple[float, float]:
    """Return user coordinates, falling back to city center or restaurant coords."""
    if user_lat is not None and user_lng is not None:
        return user_lat, user_lng
    city_coords = CITY_CENTER_COORDS.get(city.strip().lower())
    if city_coords is not None:
        return city_coords
    return fallback_lat, fallback_lng


def estimate_travel_minutes(
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float,
    user_lng: float,
) -> int:
    """Estimate courier travel minutes from restaurant to user location."""
    distance_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    raw_minutes = (distance_km / AVERAGE_COURIER_SPEED_KMPH) * 60.0 + DISPATCH_BUFFER_MINUTES
    return max(DISPATCH_BUFFER_MINUTES, round(raw_minutes))


def estimate_delivery_eta(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float,
    user_lng: float,
) -> int:
    """Compute total delivery ETA = prep_minutes + travel_minutes."""
    return prep_minutes + estimate_travel_minutes(
        restaurant_lat,
        restaurant_lng,
        user_lat,
        user_lng,
    )

