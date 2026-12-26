/**
 * Restaurant and menu catalog API integration.
 */

import { setState } from "../state.js";
import { apiRequest } from "./client.js";

export async function searchRestaurants(filters = {}) {
  const params = new URLSearchParams();
  if (filters.city) params.set("city", filters.city);
  if (filters.cuisine) params.set("cuisine", filters.cuisine);
  if (filters.query) params.set("query", filters.query);
  if (filters.is_open !== undefined && filters.is_open !== null) {
    params.set("is_open", String(filters.is_open));
  }
  if (filters.price_band) params.set("price_band", String(filters.price_band));
  if (filters.min_rating) params.set("min_rating", String(filters.min_rating));
  if (filters.limit) params.set("limit", String(filters.limit));
  if (filters.offset) params.set("offset", String(filters.offset));

  const qs = params.toString();
  const restaurants = await apiRequest(`/api/v1/restaurants${qs ? `?${qs}` : ""}`);
  setState({ restaurants });
  return restaurants;
}

export async function getRestaurant(restaurantId) {
  const restaurant = await apiRequest(`/api/v1/restaurants/${encodeURIComponent(restaurantId)}`);
  setState({ selectedRestaurant: restaurant });
  return restaurant;
}

export async function getMenu(restaurantId, filters = {}) {
  const params = new URLSearchParams();
  if (filters.diet) params.set("diet", filters.diet);
  if (Array.isArray(filters.exclude_allergens)) {
    for (const allergen of filters.exclude_allergens) {
      if (allergen) params.append("exclude_allergens", allergen);
    }
  }
  if (filters.max_spice_level !== undefined && filters.max_spice_level !== null) {
    params.set("max_spice_level", String(filters.max_spice_level));
  }
  if (filters.max_price) params.set("max_price", String(filters.max_price));
  if (filters.max_eta_minutes) params.set("max_eta_minutes", String(filters.max_eta_minutes));
  if (filters.query) params.set("query", filters.query);

  const qs = params.toString();
  const menu = await apiRequest(
    `/api/v1/restaurants/${encodeURIComponent(restaurantId)}/menu${qs ? `?${qs}` : ""}`
  );
  setState({ menu, selectedRestaurant: menu.restaurant });
  return menu;
}

