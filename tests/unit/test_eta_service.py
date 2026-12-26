"""Unit tests for Haversine ETA calculation."""

from app.services.eta_service import (
    DISPATCH_BUFFER_MINUTES,
    estimate_delivery_eta,
    estimate_travel_minutes,
    haversine_km,
    resolve_user_coords,
)


def test_haversine_same_point_is_zero() -> None:
    """Distance between identical coordinates must be zero."""
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0.0


def test_eta_equals_prep_plus_travel_minutes() -> None:
    """Total delivery ETA must equal prep_minutes + travel_minutes."""
    travel = estimate_travel_minutes(13.04221, 77.61355, 12.9716, 77.5946)
    assert travel >= DISPATCH_BUFFER_MINUTES
    total_eta = estimate_delivery_eta(10, 13.04221, 77.61355, 12.9716, 77.5946)
    assert total_eta == 10 + travel


def test_resolve_user_coords_falls_back_to_city_center() -> None:
    """Missing user lat/lng must fall back to configured city center."""
    lat, lng = resolve_user_coords("Bengaluru", None, None, 0.0, 0.0)
    assert (lat, lng) == (12.9716, 77.5946)

