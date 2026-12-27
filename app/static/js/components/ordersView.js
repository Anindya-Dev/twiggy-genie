/**
 * Dedicated Orders History, Active Order Progress Bar, and Cancellation View.
 */

import { cancelOrder, listOrders } from "../api/orders.js";
import { getState } from "../state.js";
import { getDishImage } from "./foodMedia.js";

const LIFECYCLE_STAGES = [
  { key: "PLACED", label: "Placed" },
  { key: "CONFIRMED", label: "Confirmed" },
  { key: "PREPARING", label: "Preparing" },
  { key: "OUT_FOR_DELIVERY", label: "On Way" },
  { key: "DELIVERED", label: "Delivered" },
];

let activeOrderFilter = "all";

export async function refreshAndRenderOrders() {
  if (getState().token) {
    await listOrders().catch(() => {});
  }
}

export function renderOrdersView() {
  const container = document.getElementById("orders-view-list");
  if (!container) return;

  const { orders, user } = getState();
  container.replaceChildren();

  if (!user) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "Sign in to view your orders and live delivery tracking.";
    container.appendChild(empty);
    return;
  }

  if (!orders.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No orders placed yet. Ask Twiggy Genie or explore a restaurant menu to order.";
    container.appendChild(empty);
    return;
  }

  // Filter tabs (All / Active / Delivered / Cancelled)
  const filterRow = document.createElement("div");
  filterRow.className = "orders-filter-row";
  const filters = [
    { id: "all", label: `All (${orders.length})` },
    { id: "active", label: "Active" },
    { id: "delivered", label: "Delivered" },
    { id: "cancelled", label: "Cancelled" },
  ];
  for (const f of filters) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `category-pill${activeOrderFilter === f.id ? " is-active" : ""}`;
    btn.textContent = f.label;
    btn.addEventListener("click", () => {
      activeOrderFilter = f.id;
      renderOrdersView();
    });
    filterRow.appendChild(btn);
  }
  container.appendChild(filterRow);

  const filtered = orders.filter((o) => {
    if (activeOrderFilter === "active") return !["DELIVERED", "CANCELLED"].includes(o.status);
    if (activeOrderFilter === "delivered") return o.status === "DELIVERED";
    if (activeOrderFilter === "cancelled") return o.status === "CANCELLED";
    return true;
  });

  if (!filtered.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = `No ${activeOrderFilter} orders found.`;
    container.appendChild(empty);
    return;
  }

  const grid = document.createElement("div");
  grid.className = "orders-grid";

  for (const order of filtered) {
    const card = document.createElement("article");
    card.className = "order-card-modern";

    const head = document.createElement("div");
    head.className = "order-card-head";

    const left = document.createElement("div");
    left.style.display = "flex";
    left.style.gap = "0.75rem";
    left.style.alignItems = "center";

    const firstDishName = order.items[0]?.dish_name || "Food Order";
    const thumb = document.createElement("img");
    thumb.className = "order-card-thumb";
    thumb.src = getDishImage(firstDishName);
    thumb.alt = firstDishName;
    thumb.onerror = () => {
      thumb.src = "/static/images/plate.svg";
    };

    const titleWrap = document.createElement("div");
    const idStrong = document.createElement("strong");
    idStrong.style.display = "block";
    idStrong.textContent = `Order #${order.id.slice(0, 8)} • ₹${order.total_amount}`;
    const meta = document.createElement("span");
    meta.style.fontSize = "0.8rem";
    meta.style.color = "var(--text-secondary)";
    meta.textContent = `${order.items.map((i) => `${i.quantity}× ${i.dish_name}`).join(", ")} • ETA ${order.estimated_delivery_minutes} min`;
    titleWrap.append(idStrong, meta);
    left.append(thumb, titleWrap);

    const statusBadge = document.createElement("span");
    statusBadge.className = order.status === "CANCELLED" ? "status-badge coral" : "status-badge green";
    statusBadge.textContent = order.status.replaceAll("_", " ");
    head.append(left, statusBadge);

    card.appendChild(head);

    if (order.status === "CANCELLED") {
      const cancelNote = document.createElement("div");
      cancelNote.style.fontSize = "0.82rem";
      cancelNote.style.color = "var(--accent-danger)";
      cancelNote.style.fontWeight = "600";
      cancelNote.textContent = "This order was cancelled.";
      card.appendChild(cancelNote);
    } else {
      const track = document.createElement("div");
      track.className = "order-progress-track";
      const currentIdx = LIFECYCLE_STAGES.findIndex((s) => s.key === order.status);
      LIFECYCLE_STAGES.forEach((stage, idx) => {
        const step = document.createElement("div");
        step.className = `order-progress-step${idx <= currentIdx ? " is-done" : ""}`;
        const bar = document.createElement("div");
        bar.className = "order-progress-bar";
        const label = document.createElement("span");
        label.className = "order-progress-label";
        label.textContent = stage.label;
        step.append(bar, label);
        track.appendChild(step);
      });
      card.appendChild(track);
    }

    const errorBox = document.createElement("div");
    errorBox.className = "error-banner";
    errorBox.style.display = "none";

    if (["PLACED", "CONFIRMED"].includes(order.status)) {
      const actions = document.createElement("div");
      actions.style.display = "flex";
      actions.style.justifyContent = "flex-end";
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn-danger";
      cancelBtn.textContent = "Cancel Order";
      cancelBtn.addEventListener("click", async () => {
        errorBox.style.display = "none";
        try {
          await cancelOrder(order.id);
        } catch (err) {
          errorBox.textContent = err.message;
          errorBox.style.display = "block";
        }
      });
      actions.appendChild(cancelBtn);
      card.append(actions, errorBox);
    }

    grid.appendChild(card);
  }

  container.appendChild(grid);
}
