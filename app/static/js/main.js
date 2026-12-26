/**
 * Phase 3 application bootstrap & component orchestration.
 * Uses textContent / DOM nodes exclusively for XSS-safe rendering.
 */

import { streamAgentChat } from "./api/agent.js";
import { fetchMe } from "./api/auth.js";
import { addToCart, fetchCart } from "./api/cart.js";
import { getMenu, searchRestaurants } from "./api/catalog.js";
import { listOrders } from "./api/orders.js";
import { openCartDrawer, renderCartDrawer } from "./components/cartDrawer.js";
import { openCheckoutModal } from "./components/checkoutModal.js";
import { getDishImage } from "./components/foodMedia.js";
import { renderOrdersView } from "./components/ordersView.js";
import { openProfileModal } from "./components/profileModal.js";
import { renderRestaurantsGrid } from "./components/restaurants.js";
import { getState, setState, subscribe } from "./state.js";

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function renderCartCounts(cart) {
  const count = String(cart?.total_items ?? 0);
  for (const id of ["mobile-cart-count", "sidebar-cart-count", "desktop-cart-count"]) {
    const node = document.getElementById(id);
    if (node) node.textContent = count;
  }
}

function renderGeniePicks(dishes, user) {
  const container = document.getElementById("genie-picks-container");
  if (!container) return;
  container.replaceChildren();
  container.className = user && dishes.length ? "discovery-grid" : "empty-state";

  if (!user) {
    container.textContent =
      "Set an evaluation profile to load personalized recommendations from real restaurant menus.";
    return;
  }

  if (!dishes.length) {
    container.textContent = "No dishes matched your dietary and allergen restrictions.";
    return;
  }

  for (const d of dishes.slice(0, 3)) {
    const card = el("article", "surface-card");
    card.style.display = "flex";
    card.style.flexDirection = "column";
    card.style.gap = "0.45rem";

    const img = document.createElement("img");
    img.className = "dish-thumb";
    img.loading = "lazy";
    img.src = getDishImage(d.name);
    img.alt = d.name;
    img.onerror = () => {
      img.src = "/static/images/plate.svg";
    };

    const title = el("h4", null, d.name);
    title.style.margin = "0";
    const info = el(
      "div",
      null,
      `₹${d.price} • ${d.veg_type.toUpperCase()} • ${d.estimated_delivery_minutes ?? d.prep_minutes} min`
    );
    info.style.color = "var(--text-secondary)";
    info.style.fontSize = "0.84rem";

    const addBtn = el("button", "btn-lime", "+ Add");
    addBtn.type = "button";
    addBtn.style.alignSelf = "flex-start";
    addBtn.addEventListener("click", async () => {
      try {
        await addToCart(d.id, 1);
      } catch (err) {
        setState({
          agentActivity: [...getState().agentActivity, { stage: "error", label: err.message }],
        });
      }
    });

    card.append(img, title, info, addBtn);
    container.appendChild(card);
  }
}

function renderAgentActivity(activity, chatMessages) {
  const log = document.getElementById("agent-activity-log");
  if (!log) return;
  log.replaceChildren();

  if (!activity.length && !chatMessages.length) {
    log.className = "empty-state";
    log.textContent =
      "Waiting for your first Genie request. Real-time SSE events from /api/v1/agent/chat/stream will appear here.";
    return;
  }

  log.className = "";
  const list = el("div");
  list.style.display = "flex";
  list.style.flexDirection = "column";
  list.style.gap = "0.45rem";

  for (const step of activity) {
    const row = el("div", "status-badge purple", step.label);
    row.style.justifyContent = "flex-start";
    list.appendChild(row);
  }

  const lastAi = [...chatMessages].reverse().find((m) => m.role === "assistant");
  if (lastAi) {
    const reply = el("p", null, lastAi.text);
    reply.style.margin = "0.65rem 0 0";
    reply.style.fontSize = "0.88rem";
    list.appendChild(reply);

    const payload = lastAi.payload;
    if (payload?.confirmation_id) {
      const confirmBtn = el(
        "button",
        "btn-lime",
        `Review & Checkout (₹${payload.total_amount})`
      );
      confirmBtn.type = "button";
      confirmBtn.style.marginTop = "0.5rem";
      confirmBtn.addEventListener("click", () => {
        openCheckoutModal(() => {
          document.getElementById("orders-section")?.scrollIntoView({ behavior: "smooth" });
        });
      });
      list.appendChild(confirmBtn);
    }
  }

  log.appendChild(list);
}

function renderProfileButton(user) {
  const btn = document.getElementById("desktop-profile-btn");
  if (!btn) return;
  btn.textContent = user ? `${user.diet.toUpperCase()} • ${user.city}` : "Set Eval Profile";
}

function renderCityPills(city) {
  for (const id of ["mobile-city-btn", "desktop-city-btn"]) {
    const btn = document.getElementById(id);
    if (btn) btn.textContent = city;
  }
}

async function loadLiveCatalog(city, user, category = "all", query = "") {
  const filters = { city, is_open: true, limit: 12 };
  if (category === "desserts") filters.cuisine = "Desserts";
  if (query.trim()) filters.query = query.trim();

  const restaurants = await searchRestaurants(filters);
  if (user && restaurants.length) {
    const menuFilters = {
      diet: category === "veg" || category === "nonveg" || category === "jain" ? category : user.diet,
      exclude_allergens: user.allergens,
      max_price: user.budget || undefined,
    };
    const menu = await getMenu(restaurants[0].id, menuFilters);
    setState({ geniePicks: menu.dishes });
  }
}

async function handleGenieSubmit(message) {
  const trimmed = message.trim();
  if (!trimmed) return;
  if (!getState().token) {
    openProfileModal(async (user) => {
      await loadLiveCatalog(user.city, user, getState().activeCategory);
    });
    return;
  }
  try {
    await streamAgentChat(trimmed);
  } catch (err) {
    setState({
      agentActivity: [...getState().agentActivity, { stage: "error", label: err.message }],
    });
  }
}

function handleNavigation(view) {
  for (const btn of document.querySelectorAll("[data-view]")) {
    btn.classList.toggle("is-active", btn.dataset.view === view);
  }
  if (view === "cart") {
    openCartDrawer();
  } else if (view === "profile") {
    openProfileModal(async (user) => {
      await loadLiveCatalog(user.city, user, getState().activeCategory);
    });
  } else if (view === "restaurants") {
    document.getElementById("restaurants-section")?.scrollIntoView({ behavior: "smooth" });
  } else if (view === "orders") {
    document.getElementById("orders-section")?.scrollIntoView({ behavior: "smooth" });
  } else if (view === "chat") {
    document.getElementById("hero-search-input")?.focus();
  } else {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
}

subscribe((s) => {
  renderCartCounts(s.cart);
  renderRestaurantsGrid(s.restaurants);
  renderGeniePicks(s.geniePicks, s.user);
  renderAgentActivity(s.agentActivity, s.chatMessages);
  renderProfileButton(s.user);
  renderCityPills(s.city);
  renderCartDrawer();
  renderOrdersView();
});

async function bootstrap() {
  const form = document.getElementById("hero-search-form");
  const input = document.getElementById("hero-search-input");
  form?.addEventListener("submit", (e) => {
    e.preventDefault();
    if (input) {
      const msg = input.value;
      input.value = "";
      handleGenieSubmit(msg);
    }
  });

  for (const chip of document.querySelectorAll(".prompt-chip")) {
    chip.addEventListener("click", () => handleGenieSubmit(chip.textContent || ""));
  }

  for (const pill of document.querySelectorAll(".category-pill")) {
    pill.addEventListener("click", async () => {
      for (const p of document.querySelectorAll(".category-pill")) p.classList.remove("is-active");
      pill.classList.add("is-active");
      const category = pill.dataset.category || "all";
      setState({ activeCategory: category });
      await loadLiveCatalog(getState().city, getState().user, category).catch(() => {});
    });
  }

  for (const navBtn of document.querySelectorAll("[data-view]")) {
    navBtn.addEventListener("click", () => handleNavigation(navBtn.dataset.view));
  }

  const openProfile = () =>
    openProfileModal(async (user) => {
      await loadLiveCatalog(user.city, user, getState().activeCategory);
    });

  document.getElementById("desktop-profile-btn")?.addEventListener("click", openProfile);
  document.getElementById("desktop-city-btn")?.addEventListener("click", openProfile);
  document.getElementById("mobile-city-btn")?.addEventListener("click", openProfile);
  document.getElementById("desktop-cart-btn")?.addEventListener("click", openCartDrawer);
  document.getElementById("mobile-cart-btn")?.addEventListener("click", openCartDrawer);

  document.getElementById("restaurant-filter-btn")?.addEventListener("click", async () => {
    const q = document.getElementById("restaurant-filter-input")?.value || "";
    await loadLiveCatalog(getState().city, getState().user, getState().activeCategory, q).catch(
      () => {}
    );
  });

  document.getElementById("refresh-orders-btn")?.addEventListener("click", async () => {
    if (getState().token) await listOrders().catch(() => {});
  });

  try {
    const user = await fetchMe();
    if (user) {
      await fetchCart().catch(() => {});
      await listOrders().catch(() => {});
    }
    await loadLiveCatalog(getState().city, user);
  } catch {
    // Graceful fallback if unauthenticated
  }
}

window.addEventListener("DOMContentLoaded", bootstrap);
