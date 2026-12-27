/**
 * Checkout & Confirmation Modal (POST /api/v1/orders/confirm -> POST /api/v1/orders).
 * Enforces single-use confirmation token and >₹2,000 high-value re-confirmation.
 */

import { placeOrder, previewAndConfirmOrder } from "../api/orders.js";
import { getState } from "../state.js";

export async function openCheckoutModal(onOrderPlaced) {
  const backdrop = document.getElementById("checkout-modal-backdrop");
  if (!backdrop) return;
  backdrop.classList.remove("hidden");
  backdrop.replaceChildren();

  const card = document.createElement("div");
  card.className = "modal-card";
  card.textContent = "Validating cart policies & generating confirmation token...";
  backdrop.appendChild(card);

  try {
    const confirmation = await previewAndConfirmOrder();
    renderCheckoutCard(backdrop, confirmation, onOrderPlaced);
  } catch (err) {
    card.replaceChildren();
    const errDiv = document.createElement("div");
    errDiv.className = "alert-banner";
    errDiv.textContent = err.message;
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "btn-secondary";
    closeBtn.textContent = "Close";
    closeBtn.addEventListener("click", closeCheckoutModal);
    card.append(errDiv, closeBtn);
  }
}

export function closeCheckoutModal() {
  document.getElementById("checkout-modal-backdrop")?.classList.add("hidden");
}

function renderCheckoutCard(backdrop, confirmation, onOrderPlaced) {
  const { cart } = getState();
  backdrop.replaceChildren();

  const card = document.createElement("div");
  card.className = "modal-card";
  card.setAttribute("role", "dialog");
  card.setAttribute("aria-label", "Order Confirmation");

  const header = document.createElement("div");
  header.className = "section-header";
  const h2 = document.createElement("h2");
  h2.className = "section-title";
  h2.textContent = "Confirm Your Order";
  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn-secondary";
  closeBtn.textContent = "Close";
  closeBtn.addEventListener("click", closeCheckoutModal);
  header.append(h2, closeBtn);
  card.appendChild(header);

  const summary = document.createElement("div");
  summary.className = "surface-card";
  summary.style.marginBottom = "1rem";

  const totalP = document.createElement("p");
  totalP.style.margin = "0 0 0.35rem";
  totalP.style.fontSize = "1.15rem";
  totalP.style.fontWeight = "700";
  totalP.textContent = `Server-Verified Total: ₹${confirmation.total_amount}`;

  const tokenP = document.createElement("p");
  tokenP.style.margin = "0 0 0.35rem";
  tokenP.style.fontSize = "0.82rem";
  tokenP.style.color = "var(--text-secondary)";
  tokenP.textContent = `Confirmation ID: ${confirmation.confirmation_id.slice(0, 14)}... • Expires: ${new Date(confirmation.expires_at).toLocaleTimeString()}`;

  const itemsP = document.createElement("p");
  itemsP.style.margin = "0";
  itemsP.style.fontSize = "0.85rem";
  itemsP.style.color = "var(--text-secondary)";
  itemsP.textContent = cart?.items?.map((i) => `${i.quantity}× ${i.dish_name}`).join(", ") || "";

  summary.append(totalP, tokenP, itemsP);
  card.appendChild(summary);

  const alertBox = document.createElement("div");
  alertBox.className = "alert-banner";
  alertBox.style.display = "none";
  card.appendChild(alertBox);

  let hvCheckbox = null;
  if (confirmation.requires_high_value_reconfirm) {
    const hvBox = document.createElement("div");
    hvBox.className = "alert-banner";
    const label = document.createElement("label");
    label.style.display = "flex";
    label.style.alignItems = "center";
    label.style.gap = "0.6rem";
    label.style.cursor = "pointer";

    hvCheckbox = document.createElement("input");
    hvCheckbox.type = "checkbox";
    hvCheckbox.id = "high-value-confirm-checkbox";
    hvCheckbox.style.width = "20px";
    hvCheckbox.style.height = "20px";

    const span = document.createElement("span");
    span.textContent =
      "High-Value Order (>₹2,000): I explicitly confirm placing this high-value order.";

    label.append(hvCheckbox, span);
    hvBox.appendChild(label);
    card.appendChild(hvBox);
  }

  const placeBtn = document.createElement("button");
  placeBtn.type = "button";
  placeBtn.className = "btn-primary";
  placeBtn.style.width = "100%";
  placeBtn.textContent = `Place Order (₹${confirmation.total_amount})`;

  placeBtn.addEventListener("click", async () => {
    alertBox.style.display = "none";
    if (confirmation.requires_high_value_reconfirm && !hvCheckbox?.checked) {
      alertBox.textContent = "Please check the high-value re-confirmation box above ₹2,000.";
      alertBox.style.display = "block";
      return;
    }

    placeBtn.disabled = true;
    placeBtn.textContent = "Placing Order...";
    try {
      const order = await placeOrder({
        confirmationId: confirmation.confirmation_id,
        highValueConfirmed: Boolean(hvCheckbox?.checked),
      });
      closeCheckoutModal();
      if (onOrderPlaced) onOrderPlaced(order);
    } catch (err) {
      alertBox.textContent = err.message;
      alertBox.style.display = "block";
      placeBtn.disabled = false;
      placeBtn.textContent = `Place Order (₹${confirmation.total_amount})`;
    }
  });

  card.appendChild(placeBtn);
  backdrop.appendChild(card);
}

