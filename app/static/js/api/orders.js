/**
 * Order confirmation, placement, tracking, and cancellation API integration.
 */

import { setState } from "../state.js";
import { fetchCart } from "./cart.js";
import { apiRequest } from "./client.js";

function generateIdempotencyKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export async function previewAndConfirmOrder() {
  const confirmation = await apiRequest("/api/v1/orders/confirm", {
    method: "POST",
  });
  setState({ confirmation });
  return confirmation;
}

export async function placeOrder({
  confirmationId,
  highValueConfirmed = false,
  idempotencyKey = generateIdempotencyKey(),
}) {
  const order = await apiRequest("/api/v1/orders", {
    method: "POST",
    body: {
      idempotency_key: idempotencyKey,
      confirmation_id: confirmationId,
      high_value_confirmed: Boolean(highValueConfirmed),
    },
  });
  setState({ activeOrder: order, confirmation: null });
  await fetchCart().catch(() => {});
  await listOrders().catch(() => {});
  return order;
}

export async function listOrders() {
  const orders = await apiRequest("/api/v1/orders", { method: "GET" });
  setState({ orders });
  return orders;
}

export async function trackOrder(orderId) {
  const order = await apiRequest(`/api/v1/orders/${encodeURIComponent(orderId)}`, {
    method: "GET",
  });
  setState({ activeOrder: order });
  return order;
}

export async function advanceOrder(orderId) {
  const order = await apiRequest(`/api/v1/orders/${encodeURIComponent(orderId)}/advance`, {
    method: "POST",
  });
  setState({ activeOrder: order });
  await listOrders().catch(() => {});
  return order;
}

export async function cancelOrder(orderId) {
  const order = await apiRequest(`/api/v1/orders/${encodeURIComponent(orderId)}/advance`, {
    method: "POST",
    body: { target_status: "CANCELLED" },
  });
  setState({ activeOrder: order });
  await listOrders().catch(() => {});
  return order;
}

