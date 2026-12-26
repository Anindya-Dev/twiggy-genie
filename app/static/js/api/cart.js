/**
 * Shopping cart API integration with optimistic concurrency (Cart.version).
 */

import { getState, setState } from "../state.js";
import { apiRequest } from "./client.js";

export async function fetchCart() {
  const cart = await apiRequest("/api/v1/cart", { method: "GET" });
  setState({ cart, confirmation: null });
  return cart;
}

export async function addToCart(dishId, quantity = 1) {
  const expectedVersion = getState().cart?.version ?? null;
  try {
    const cart = await apiRequest("/api/v1/cart/items", {
      method: "POST",
      body: {
        dish_id: dishId,
        quantity,
        expected_version: expectedVersion,
      },
    });
    setState({ cart, confirmation: null });
    return cart;
  } catch (err) {
    if (err?.code === "cart_version_conflict") {
      await fetchCart().catch(() => {});
    }
    throw err;
  }
}

export async function updateCartItem(dishId, quantity) {
  const expectedVersion = getState().cart?.version ?? null;
  try {
    const cart = await apiRequest(`/api/v1/cart/items/${encodeURIComponent(dishId)}`, {
      method: "PATCH",
      body: {
        quantity,
        expected_version: expectedVersion,
      },
    });
    setState({ cart, confirmation: null });
    return cart;
  } catch (err) {
    if (err?.code === "cart_version_conflict") {
      await fetchCart().catch(() => {});
    }
    throw err;
  }
}

export async function removeCartItem(dishId) {
  return updateCartItem(dishId, 0);
}

export async function clearCart() {
  const expectedVersion = getState().cart?.version ?? null;
  const qs = expectedVersion ? `?expected_version=${expectedVersion}` : "";
  try {
    const cart = await apiRequest(`/api/v1/cart${qs}`, { method: "DELETE" });
    setState({ cart, confirmation: null });
    return cart;
  } catch (err) {
    if (err?.code === "cart_version_conflict") {
      await fetchCart().catch(() => {});
    }
    throw err;
  }
}

