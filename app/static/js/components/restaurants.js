/**
 * Restaurant Discovery grid with search/open filters and Menu Modal trigger.
 */

import { getDishImage } from "./foodMedia.js";
import { openMenuModal } from "./menuModal.js";

export function renderRestaurantsGrid(restaurants) {
  const grid = document.getElementById("restaurants-grid");
  const label = document.getElementById("restaurant-count-label");
  if (!grid) return;

  grid.replaceChildren();
  if (label) label.textContent = `${restaurants.length} found`;

  if (!restaurants.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No restaurants matched your current filter.";
    grid.appendChild(empty);
    return;
  }

  for (const r of restaurants) {
    const card = document.createElement("article");
    card.className = "surface-card";
    card.style.display = "flex";
    card.style.flexDirection = "column";
    card.style.gap = "0.55rem";
    card.style.cursor = "pointer";

    const img = document.createElement("img");
    img.className = "dish-thumb";
    img.loading = "lazy";
    img.src = getDishImage(r.cuisine, r.cuisine);
    img.alt = `${r.name} (${r.cuisine})`;
    img.onerror = () => {
      img.src = "/static/images/plate.svg";
    };

    const title = document.createElement("h3");
    title.className = "section-title";
    title.style.fontSize = "1.05rem";
    title.textContent = r.name;

    const meta = document.createElement("div");
    meta.style.color = "var(--text-secondary)";
    meta.style.fontSize = "0.85rem";
    meta.textContent = `${r.cuisine} • ★ ${r.rating} • ${r.estimated_travel_minutes ?? "--"} min • ${"₹".repeat(r.price_band || 1)}`;

    const row = document.createElement("div");
    row.style.display = "flex";
    row.style.alignItems = "center";
    row.style.justifyContent = "space-between";
    row.style.marginTop = "auto";

    const badge = document.createElement("span");
    badge.className = r.is_open ? "status-badge lime" : "status-badge purple";
    badge.textContent = r.is_open ? "Open Now" : "Closed";

    const menuBtn = document.createElement("button");
    menuBtn.type = "button";
    menuBtn.className = "btn-secondary";
    menuBtn.textContent = "View Menu";
    menuBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      openMenuModal(r.id);
    });

    row.append(badge, menuBtn);
    card.append(img, title, meta, row);
    card.addEventListener("click", () => openMenuModal(r.id));
    grid.appendChild(card);
  }
}

