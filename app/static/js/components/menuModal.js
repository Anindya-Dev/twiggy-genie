/**
 * Restaurant Menu Modal (GET /api/v1/restaurants/{id}/menu + Add to Cart).
 */

import { addToCart, clearCart } from "../api/cart.js";
import { getMenu } from "../api/catalog.js";
import { getState } from "../state.js";
import { getDishImage } from "./foodMedia.js";
import { openProfileModal } from "./profileModal.js";

export async function openMenuModal(restaurantId) {
  const backdrop = document.getElementById("menu-modal-backdrop");
  if (!backdrop) return;
  backdrop.classList.remove("hidden");
  backdrop.replaceChildren();

  const card = document.createElement("div");
  card.className = "modal-card";
  card.textContent = "Loading menu...";
  backdrop.appendChild(card);

  try {
    const { user } = getState();
    const menu = await getMenu(restaurantId, {
      diet: user?.diet,
      exclude_allergens: user?.allergens,
    });
    renderMenuCard(backdrop, menu);
  } catch (err) {
    card.textContent = err.message;
  }
}

export function closeMenuModal() {
  document.getElementById("menu-modal-backdrop")?.classList.add("hidden");
}

function renderMenuCard(backdrop, menu) {
  backdrop.replaceChildren();
  const card = document.createElement("div");
  card.className = "modal-card";
  card.setAttribute("role", "dialog");
  card.setAttribute("aria-label", `${menu.restaurant.name} Menu`);

  const header = document.createElement("div");
  header.className = "section-header";
  const titleWrap = document.createElement("div");
  const h2 = document.createElement("h2");
  h2.className = "section-title";
  h2.textContent = menu.restaurant.name;
  const sub = document.createElement("div");
  sub.style.color = "var(--text-secondary)";
  sub.style.fontSize = "0.85rem";
  sub.textContent = `${menu.restaurant.city} • ${menu.restaurant.cuisine} • ★ ${menu.restaurant.rating}`;
  titleWrap.append(h2, sub);

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn-secondary";
  closeBtn.textContent = "Close";
  closeBtn.addEventListener("click", closeMenuModal);
  header.append(titleWrap, closeBtn);
  card.appendChild(header);

  const alertBox = document.createElement("div");
  alertBox.className = "alert-banner";
  alertBox.style.display = "none";
  card.appendChild(alertBox);

  if (!menu.dishes.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No dishes matched your active dietary or allergen profile.";
    card.appendChild(empty);
    backdrop.appendChild(card);
    return;
  }

  const list = document.createElement("div");
  list.className = "discovery-grid";
  list.style.gridTemplateColumns = "repeat(auto-fill, minmax(220px, 1fr))";

  for (const dish of menu.dishes) {
    const item = document.createElement("article");
    item.className = "surface-card";
    item.style.display = "flex";
    item.style.flexDirection = "column";
    item.style.gap = "0.45rem";

    const img = document.createElement("img");
    img.className = "dish-thumb";
    img.loading = "lazy";
    img.src = getDishImage(dish.name, menu.restaurant.cuisine);
    img.alt = dish.name;
    img.onerror = () => {
      img.src = "/static/images/plate.svg";
    };

    const name = document.createElement("h4");
    name.style.margin = "0";
    name.textContent = dish.name;

    const tags = [dish.veg_type.toUpperCase()];
    if (dish.jain_friendly) tags.push("JAIN");
    tags.push(`Spice ${dish.spice_level}/5`);

    const meta = document.createElement("div");
    meta.style.fontSize = "0.8rem";
    meta.style.color = "var(--text-secondary)";
    meta.textContent = `${tags.join(" • ")} • ${dish.estimated_delivery_minutes ?? dish.prep_minutes} min`;

    const allergens = document.createElement("div");
    allergens.style.fontSize = "0.78rem";
    allergens.style.color = dish.allergens?.length ? "var(--accent-danger)" : "var(--accent-green)";
    allergens.textContent = dish.allergens?.length
      ? `Allergens: ${dish.allergens.join(", ")}`
      : "No listed allergens";

    const priceRow = document.createElement("div");
    priceRow.style.display = "flex";
    priceRow.style.alignItems = "center";
    priceRow.style.justifyContent = "space-between";
    priceRow.style.gap = "0.5rem";
    priceRow.style.marginTop = "auto";

    const price = document.createElement("strong");
    price.textContent = `₹${dish.price}`;

    const qtyInput = document.createElement("input");
    qtyInput.type = "number";
    qtyInput.min = "1";
    qtyInput.max = "20";
    qtyInput.value = "1";
    qtyInput.className = "form-input";
    qtyInput.style.width = "64px";
    qtyInput.setAttribute("aria-label", `Quantity for ${dish.name}`);

    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.className = "btn-primary";
    addBtn.textContent = "+ Add";
    addBtn.addEventListener("click", async () => {
      alertBox.style.display = "none";
      if (!getState().token) {
        closeMenuModal();
        openProfileModal();
        return;
      }
      const qty = Math.max(1, Number(qtyInput.value) || 1);
      addBtn.disabled = true;
      try {
        await addToCart(dish.id, qty);
        alertBox.className = "alert-banner success";
        alertBox.textContent = `Added ${qty}x ${dish.name} to cart.`;
        alertBox.style.display = "block";
      } catch (err) {
        alertBox.className = "alert-banner";
        alertBox.replaceChildren();
        const msg = document.createElement("span");
        msg.textContent = err.message;
        alertBox.appendChild(msg);
        if (err.code === "different_restaurant") {
          const resetBtn = document.createElement("button");
          resetBtn.type = "button";
          resetBtn.className = "btn-secondary";
          resetBtn.style.marginLeft = "0.5rem";
          resetBtn.textContent = "Clear Cart & Add";
          resetBtn.addEventListener("click", async () => {
            await clearCart();
            await addToCart(dish.id, qty);
            alertBox.className = "alert-banner success";
            alertBox.textContent = `Cleared previous cart and added ${qty}x ${dish.name}.`;
          });
          alertBox.appendChild(resetBtn);
        }
        alertBox.style.display = "block";
      } finally {
        addBtn.disabled = false;
      }
    });

    priceRow.append(price, qtyInput, addBtn);
    item.append(img, name, meta, allergens, priceRow);
    list.appendChild(item);
  }

  card.appendChild(list);
  backdrop.appendChild(card);
}

