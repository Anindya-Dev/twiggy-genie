/**
 * Restaurant Discovery grid with search/open filters and Menu Modal trigger.
 */

import { getDishImage } from "./foodMedia.js";
import { openMenuModal } from "./menuModal.js";

export function renderRestaurantsGrid(restaurants, pagination = null) {
  const grid = document.getElementById("restaurants-grid");
  const label = document.getElementById("restaurant-count-label");
  const pager = document.getElementById("restaurants-pagination");
  if (!grid) return;

  grid.replaceChildren();
  if (label) label.textContent = `${restaurants.length} shown`;

  if (!restaurants.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No restaurants matched your current filter.";
    grid.appendChild(empty);
    return;
  }

  for (const r of restaurants) {
    const card = document.createElement("article");
    card.className = "food-card";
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
    badge.className = r.is_open ? "status-badge green" : "status-badge coral";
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

  if (pager && pagination) {
    pager.replaceChildren();
    const totalPages = Math.max(
      1,
      Math.ceil((pagination.totalRestaurants || restaurants.length) / (pagination.pageSize || 6))
    );

    const prevBtn = document.createElement("button");
    prevBtn.type = "button";
    prevBtn.className = "btn-secondary";
    prevBtn.textContent = "Previous";
    prevBtn.disabled = pagination.page <= 0;
    prevBtn.addEventListener("click", () => pagination.onPageChange(pagination.page - 1));

    const numRow = document.createElement("div");
    numRow.className = "pagination-numbers";
    for (let i = 0; i < totalPages; i++) {
      const numBtn = document.createElement("button");
      numBtn.type = "button";
      numBtn.className = `page-num-btn${i === pagination.page ? " is-active" : ""}`;
      numBtn.textContent = String(i + 1);
      numBtn.setAttribute("aria-label", `Page ${i + 1}`);
      if (i === pagination.page) numBtn.setAttribute("aria-current", "page");
      numBtn.addEventListener("click", () => pagination.onPageChange(i));
      numRow.appendChild(numBtn);
    }

    const nextBtn = document.createElement("button");
    nextBtn.type = "button";
    nextBtn.className = "btn-secondary";
    nextBtn.textContent = "Next";
    nextBtn.disabled = pagination.page + 1 >= totalPages;
    nextBtn.addEventListener("click", () => pagination.onPageChange(pagination.page + 1));

    pager.append(prevBtn, numRow, nextBtn);
  }
}

