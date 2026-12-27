/**
 * Shopping Cart Slide-Over Drawer with optimistic concurrency (Cart.version).
 */

import { clearCart, fetchCart, removeCartItem, updateCartItem } from "../api/cart.js";
import { getState } from "../state.js";
import { openCheckoutModal } from "./checkoutModal.js";
import { getDishImage } from "./foodMedia.js";
import { openProfileModal } from "./profileModal.js";

export async function openCartDrawer() {
  const backdrop = document.getElementById("cart-drawer-backdrop");
  if (!backdrop) return;
  if (!getState().token) {
    openProfileModal();
    return;
  }
  backdrop.classList.remove("hidden");
  renderCartDrawer(backdrop);
  await fetchCart().catch(() => {});
  renderCartDrawer(backdrop);
}

export function closeCartDrawer() {
  document.getElementById("cart-drawer-backdrop")?.classList.add("hidden");
}

export function renderCartDrawer(backdrop = document.getElementById("cart-drawer-backdrop")) {
  if (!backdrop || backdrop.classList.contains("hidden")) return;
  const { cart } = getState();
  backdrop.replaceChildren();

  const panel = document.createElement("aside");
  panel.className = "drawer-panel";
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", "Shopping Cart");

  const top = document.createElement("div");
  const header = document.createElement("div");
  header.className = "section-header";
  const h2 = document.createElement("h2");
  h2.className = "section-title";
  h2.textContent = "Your Cart";
  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn-secondary";
  closeBtn.textContent = "Close";
  closeBtn.addEventListener("click", closeCartDrawer);
  header.append(h2, closeBtn);
  top.appendChild(header);

  const errorBox = document.createElement("div");
  errorBox.className = "alert-banner";
  errorBox.style.display = "none";
  top.appendChild(errorBox);

  if (!cart || !cart.items.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "Your cart is empty. Add dishes from a restaurant menu or ask your AI Genie!";
    top.appendChild(empty);
    panel.appendChild(top);
    backdrop.appendChild(panel);
    return;
  }

  const restLabel = document.createElement("div");
  restLabel.className = "status-badge coral";
  restLabel.style.marginBottom = "0.75rem";
  restLabel.textContent = `${cart.restaurant_name || cart.restaurant_id} • v${cart.version}`;
  top.appendChild(restLabel);

  const list = document.createElement("div");
  list.style.display = "flex";
  list.style.flexDirection = "column";
  list.style.gap = "0.75rem";

  for (const item of cart.items) {
    const row = document.createElement("div");
    row.className = "surface-card";
    row.style.display = "grid";
    row.style.gridTemplateColumns = "64px 1fr";
    row.style.gap = "0.75rem";
    row.style.alignItems = "center";

    const img = document.createElement("img");
    img.src = getDishImage(item.dish_name);
    img.alt = item.dish_name;
    img.loading = "lazy";
    img.style.width = "64px";
    img.style.height = "64px";
    img.style.borderRadius = "10px";
    img.style.objectFit = "cover";

    const details = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = item.dish_name;
    const price = document.createElement("div");
    price.style.fontSize = "0.84rem";
    price.style.color = "var(--text-secondary)";
    price.textContent = `₹${item.unit_price} × ${item.quantity} = ₹${item.line_total}`;

    const controls = document.createElement("div");
    controls.style.display = "flex";
    controls.style.alignItems = "center";
    controls.style.gap = "0.45rem";
    controls.style.marginTop = "0.45rem";

    const decBtn = document.createElement("button");
    decBtn.type = "button";
    decBtn.className = "btn-secondary";
    decBtn.style.minWidth = "44px";
    decBtn.textContent = "-";
    decBtn.addEventListener("click", async () => {
      try {
        await updateCartItem(item.dish_id, item.quantity - 1);
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.style.display = "block";
      }
    });

    const incBtn = document.createElement("button");
    incBtn.type = "button";
    incBtn.className = "btn-secondary";
    incBtn.style.minWidth = "44px";
    incBtn.textContent = "+";
    incBtn.addEventListener("click", async () => {
      try {
        await updateCartItem(item.dish_id, item.quantity + 1);
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.style.display = "block";
      }
    });

    const rmBtn = document.createElement("button");
    rmBtn.type = "button";
    rmBtn.className = "btn-danger";
    rmBtn.textContent = "Remove";
    rmBtn.addEventListener("click", async () => {
      try {
        await removeCartItem(item.dish_id);
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.style.display = "block";
      }
    });

    controls.append(decBtn, incBtn, rmBtn);
    details.append(name, price, controls);
    row.append(img, details);
    list.appendChild(row);
  }
  top.appendChild(list);

  const footer = document.createElement("div");
  footer.style.borderTop = "1px solid var(--border-strong)";
  footer.style.paddingTop = "1rem";

  const totalRow = document.createElement("div");
  totalRow.className = "section-header";
  const totalLbl = document.createElement("strong");
  totalLbl.textContent = `Subtotal (${cart.total_items} items)`;
  const totalVal = document.createElement("strong");
  totalVal.style.color = "var(--accent-primary)";
  totalVal.style.fontSize = "1.25rem";
  totalVal.textContent = `₹${cart.subtotal}`;
  totalRow.append(totalLbl, totalVal);

  const btnRow = document.createElement("div");
  btnRow.style.display = "flex";
  btnRow.style.gap = "0.5rem";

  const clearBtn = document.createElement("button");
  clearBtn.type = "button";
  clearBtn.className = "btn-secondary";
  clearBtn.textContent = "Clear";
  clearBtn.addEventListener("click", async () => {
    await clearCart().catch(() => {});
  });

  const checkoutBtn = document.createElement("button");
  checkoutBtn.type = "button";
  checkoutBtn.className = "btn-primary";
  checkoutBtn.style.flex = "1";
  checkoutBtn.textContent = "Preview & Checkout";
  checkoutBtn.addEventListener("click", () => {
    closeCartDrawer();
    openCheckoutModal();
  });

  btnRow.append(clearBtn, checkoutBtn);
  footer.append(totalRow, btnRow);

  panel.append(top, footer);
  backdrop.appendChild(panel);
}

