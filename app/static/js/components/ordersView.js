/**
 * Orders History, Active Order State Machine Stepper, and Cancellation View.
 */

import { advanceOrder, cancelOrder, listOrders } from "../api/orders.js";
import { getState } from "../state.js";

const LIFECYCLE_STAGES = ["PLACED", "CONFIRMED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

export async function refreshAndRenderOrders() {
  if (getState().token) {
    await listOrders().catch(() => {});
  }
  renderOrdersView();
}

export function renderOrdersView() {
  const container = document.getElementById("orders-view-list");
  if (!container) return;
  const { token, orders } = getState();
  container.replaceChildren();

  if (!token) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "Set an evaluation profile to view and track your orders.";
    container.appendChild(empty);
    return;
  }

  if (!orders.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No orders placed yet.";
    container.appendChild(empty);
    return;
  }

  const errorBox = document.createElement("div");
  errorBox.className = "alert-banner";
  errorBox.style.display = "none";
  container.appendChild(errorBox);

  for (const order of orders) {
    const card = document.createElement("article");
    card.className = "surface-card";
    card.style.marginBottom = "0.85rem";

    const top = document.createElement("div");
    top.className = "section-header";
    const idStrong = document.createElement("strong");
    idStrong.textContent = `Order #${order.id.slice(0, 8)} • ₹${order.total_amount}`;
    const statusBadge = document.createElement("span");
    statusBadge.className = order.status === "CANCELLED" ? "status-badge purple" : "status-badge lime";
    statusBadge.textContent = order.status;
    top.append(idStrong, statusBadge);

    const itemsLine = document.createElement("div");
    itemsLine.style.fontSize = "0.85rem";
    itemsLine.style.color = "var(--text-secondary)";
    itemsLine.textContent = `${order.items.map((i) => `${i.quantity}× ${i.dish_name}`).join(", ")} • ETA ${order.estimated_delivery_minutes} min`;

    const stepper = document.createElement("div");
    stepper.className = "order-stepper";
    if (order.status === "CANCELLED") {
      const pill = document.createElement("span");
      pill.className = "step-pill";
      pill.style.borderColor = "var(--accent-orange)";
      pill.style.color = "var(--accent-orange)";
      pill.textContent = "CANCELLED";
      stepper.appendChild(pill);
    } else {
      const currentIdx = LIFECYCLE_STAGES.indexOf(order.status);
      for (let idx = 0; idx < LIFECYCLE_STAGES.length; idx++) {
        const pill = document.createElement("span");
        pill.className = idx <= currentIdx ? "step-pill done" : "step-pill";
        pill.textContent = LIFECYCLE_STAGES[idx].replaceAll("_", " ");
        stepper.appendChild(pill);
      }
    }

    const actions = document.createElement("div");
    actions.style.display = "flex";
    actions.style.flexWrap = "wrap";
    actions.style.gap = "0.5rem";

    if (!["DELIVERED", "CANCELLED"].includes(order.status)) {
      const advBtn = document.createElement("button");
      advBtn.type = "button";
      advBtn.className = "btn-secondary";
      advBtn.textContent = "Advance Status";
      advBtn.addEventListener("click", async () => {
        errorBox.style.display = "none";
        try {
          await advanceOrder(order.id);
        } catch (err) {
          errorBox.textContent = err.message;
          errorBox.style.display = "block";
        }
      });
      actions.appendChild(advBtn);
    }

    if (["PLACED", "CONFIRMED"].includes(order.status)) {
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
    }

    card.append(top, itemsLine, stepper, actions);
    container.appendChild(card);
  }
}

