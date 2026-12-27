/**
 * Twiggy Genie — Light Food-Commerce Frontend Bootstrap.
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

function renderShellVisibility(user) {
  const landing = document.getElementById("landing-view");
  const shell = document.getElementById("app-shell");
  if (!landing || !shell) return;
  if (user) {
    landing.classList.add("hidden");
    shell.classList.remove("hidden");
  } else {
    shell.classList.add("hidden");
    landing.classList.remove("hidden");
  }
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
    container.textContent = "Sign in to see dishes matched to your dietary and allergen profile.";
    return;
  }

  if (!dishes.length) {
    container.textContent = "No dishes matched your current dietary, allergen, and budget filters.";
    return;
  }

  for (const d of dishes.slice(0, 3)) {
    const card = el("article", "food-card");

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

    const addBtn = el("button", "btn-primary", "+ Add to Cart");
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

function formatToolStep(step) {
  const raw = step.label || "";
  if (raw.startsWith("Executed ")) {
    const tool = raw.slice(9).trim();
    if (tool === "clear_cart") return { title: "Clearing previous cart", code: tool };
    if (tool === "search_restaurants") return { title: "Searching open restaurants", code: tool };
    if (tool.startsWith("get_menu:")) return { title: "Inspecting live menu", code: tool };
    if (tool === "add_to_cart") return { title: "Adding matched dish", code: tool };
    if (tool === "confirm_order") return { title: "Minting checkout token", code: tool };
    return { title: "Executed tool", code: tool };
  }
  if (raw.startsWith("Stage: ")) {
    return { title: `Genie ${raw.slice(7).trim()}`, code: "SSE" };
  }
  return { title: raw, code: step.stage === "error" ? "ERR" : "SSE" };
}

function renderAgentActivity(activity, chatMessages, isStreaming = false, geniePanelOpen = false) {
  const shell = document.getElementById("app-shell");
  const section = document.getElementById("genie-activity-section");
  const log = document.getElementById("agent-activity-log");
  const badge = document.getElementById("genie-sse-badge");
  const liveDot = document.getElementById("genie-live-dot");
  const reopenBtn = document.getElementById("open-genie-panel-btn");
  if (!log || !section) return;

  const hasContent = activity.length > 0 || chatMessages.length > 0;
  if (reopenBtn) {
    reopenBtn.classList.toggle("hidden", geniePanelOpen);
  }

  if (!geniePanelOpen) {
    section.classList.add("hidden");
    shell?.classList.remove("has-genie-panel");
    return;
  }

  section.classList.remove("hidden");
  shell?.classList.add("has-genie-panel");
  log.replaceChildren();

  if (!hasContent) {
    const empty = el("div", "empty-state", "Ask Twiggy Genie above to see live SSE tool execution here.");
    log.appendChild(empty);
    if (badge) {
      badge.textContent = "Ready";
      badge.className = "status-badge green";
    }
    return;
  }

  if (liveDot) {
    liveDot.classList.toggle("is-pulsing", Boolean(isStreaming));
  }
  if (badge) {
    badge.textContent = isStreaming ? "Streaming..." : "Live SSE";
    badge.className = isStreaming ? "status-badge amber" : "status-badge green";
  }

  const lastUser = [...chatMessages].reverse().find((m) => m.role === "user");
  if (lastUser) {
    log.appendChild(el("div", "exec-user-bubble", lastUser.text));
  }

  // Collapse consecutive get_menu:* tool calls into a single clean timeline step
  const groupedSteps = [];
  for (const step of activity) {
    const raw = step.label || "";
    const isMenu = raw.startsWith("Executed get_menu:");
    const prev = groupedSteps[groupedSteps.length - 1];
    if (isMenu && prev && prev.isMenuGroup) {
      prev.count += 1;
      prev.lastCode = raw.slice(9).trim();
    } else if (isMenu) {
      groupedSteps.push({
        isMenuGroup: true,
        count: 1,
        lastCode: raw.slice(9).trim(),
        stage: step.stage,
      });
    } else {
      groupedSteps.push({ ...step, isMenuGroup: false });
    }
  }

  const timeline = el("div", "exec-timeline");
  groupedSteps.forEach((step, idx) => {
    const row = el("div", "exec-step");
    const isLastActive = isStreaming && idx === groupedSteps.length - 1;
    const isErr = step.stage === "error";
    const dot = el(
      "span",
      `exec-dot${isLastActive ? " is-active" : ""}${isErr ? " is-error" : ""}`,
      isLastActive ? "" : isErr ? "!" : "✓"
    );
    const { title, code } = step.isMenuGroup
      ? {
          title: step.count > 1 ? `Inspected ${step.count} live menus` : "Inspecting live menu",
          code: step.count > 1 ? `${step.count} menus` : step.lastCode,
        }
      : formatToolStep(step);
    const labelNode = el("span", "exec-step-label", title);
    const codeNode = el("code", "exec-tool-code", code);
    row.append(dot, labelNode, codeNode);
    timeline.appendChild(row);
  });
  log.appendChild(timeline);

  const lastAi = [...chatMessages].reverse().find((m) => m.role === "assistant");
  if (lastAi) {
    const replyCard = el("div", "exec-reply-card");
    const reply = el("p", null, lastAi.text);
    reply.style.margin = "0";
    reply.style.fontSize = "0.9rem";
    reply.style.fontWeight = "500";
    replyCard.appendChild(reply);

    const payload = lastAi.payload;
    if (payload?.confirmation_id) {
      const confirmBtn = el(
        "button",
        "btn-primary",
        `Review & Checkout (₹${payload.total_amount})`
      );
      confirmBtn.type = "button";
      confirmBtn.style.alignSelf = "flex-start";
      confirmBtn.addEventListener("click", () => {
        openCheckoutModal(() => {
          handleNavigation("orders");
        });
      });
      replyCard.appendChild(confirmBtn);
    }
    log.appendChild(replyCard);
  }
}

function renderProfileIndicators(user) {
  const btn = document.getElementById("desktop-profile-btn");
  if (btn) {
    btn.textContent = user ? user.full_name : "Sign In / Profile";
  }
  const dietBadge = document.getElementById("desktop-diet-badge");
  if (dietBadge && user) {
    dietBadge.textContent = user.diet.toUpperCase();
  }
}

function renderCityPills(city) {
  for (const id of ["mobile-city-btn", "desktop-city-btn"]) {
    const btn = document.getElementById(id);
    if (btn) btn.textContent = city;
  }
}

async function loadLiveCatalog(city, user, filter = { type: "all", value: "all" }, query = "", page = 0) {
  const { restaurantPageSize } = getState();
  const params = {
    city,
    is_open: true,
    limit: 120,
    offset: 0,
  };
  if (filter.type === "cuisine" && filter.value !== "all") {
    params.cuisine = filter.value;
  }
  if (query.trim()) {
    params.query = query.trim();
  }

  const allMatching = await searchRestaurants(params);
  const totalRestaurants = allMatching.length;
  const totalPages = Math.max(1, Math.ceil(totalRestaurants / restaurantPageSize));
  const safePage = Math.min(Math.max(0, page), totalPages - 1);
  const start = safePage * restaurantPageSize;
  const pageItems = allMatching.slice(start, start + restaurantPageSize);
  setState({
    restaurants: pageItems,
    restaurantPage: safePage,
    hasMoreRestaurants: safePage + 1 < totalPages,
    totalRestaurants,
  });

  if (user && pageItems.length) {
    const targetDiet = filter.type === "diet" ? filter.value : user.diet;
    let collected = [];
    for (const r of pageItems.slice(0, 3)) {
      const menu = await getMenu(r.id, {
        diet: targetDiet,
        exclude_allergens: user.allergens,
        max_price: user.budget || undefined,
      }).catch(() => null);
      if (menu?.dishes?.length) {
        collected.push(...menu.dishes);
        if (collected.length >= 3) break;
      }
    }
    setState({ geniePicks: collected.slice(0, 3) });
  } else {
    setState({ geniePicks: [] });
  }
}

let activeFilter = { type: "all", value: "all" };

async function handleGenieSubmit(message) {
  const trimmed = message.trim();
  if (!trimmed) return;
  if (!getState().token) {
    openProfileModal(async (user) => {
      await loadLiveCatalog(user.city, user, activeFilter);
    }, "login");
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
  const homeGroup = document.getElementById("home-view-sections");
  const ordersSec = document.getElementById("orders-section");

  if (view === "cart") {
    openCartDrawer();
  } else if (view === "profile") {
    openProfileModal(async (user) => {
      await loadLiveCatalog(user.city, user, activeFilter);
    });
  } else if (view === "orders") {
    homeGroup?.classList.add("hidden");
    ordersSec?.classList.remove("hidden");
    if (getState().token) listOrders().catch(() => {});
    window.scrollTo({ top: 0, behavior: "smooth" });
  } else if (view === "restaurants") {
    ordersSec?.classList.add("hidden");
    homeGroup?.classList.remove("hidden");
    document.getElementById("restaurants-section")?.scrollIntoView({ behavior: "smooth" });
  } else if (view === "chat") {
    ordersSec?.classList.add("hidden");
    homeGroup?.classList.remove("hidden");
    setState({ geniePanelOpen: true });
    document.getElementById("hero-search-input")?.focus();
  } else {
    ordersSec?.classList.add("hidden");
    homeGroup?.classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
}

subscribe((s) => {
  renderShellVisibility(s.user);
  renderCartCounts(s.cart);
  renderRestaurantsGrid(s.restaurants, {
    page: s.restaurantPage,
    pageSize: s.restaurantPageSize,
    totalRestaurants: s.totalRestaurants,
    hasMore: s.hasMoreRestaurants,
    onPageChange: (nextPage) => {
      const q = document.getElementById("restaurant-filter-input")?.value || "";
      loadLiveCatalog(s.city, s.user, activeFilter, q, Math.max(0, nextPage)).catch(() => {});
    },
  });
  renderGeniePicks(s.geniePicks, s.user);
  renderAgentActivity(s.agentActivity, s.chatMessages, s.isStreaming, s.geniePanelOpen);
  renderProfileIndicators(s.user);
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

  document.getElementById("close-genie-panel-btn")?.addEventListener("click", () => {
    setState({ geniePanelOpen: false });
  });

  document.getElementById("open-genie-panel-btn")?.addEventListener("click", () => {
    setState({ geniePanelOpen: true });
  });

  for (const pill of document.querySelectorAll(".category-pill")) {
    pill.addEventListener("click", async () => {
      for (const p of document.querySelectorAll(".category-pill")) p.classList.remove("is-active");
      pill.classList.add("is-active");
      activeFilter = {
        type: pill.dataset.filterType || "all",
        value: pill.dataset.filterValue || "all",
      };
      const q = document.getElementById("restaurant-filter-input")?.value || "";
      await loadLiveCatalog(getState().city, getState().user, activeFilter, q, 0).catch(() => {});
    });
  }

  for (const navBtn of document.querySelectorAll("[data-view]")) {
    navBtn.addEventListener("click", () => handleNavigation(navBtn.dataset.view));
  }

  const openProfileWithTab = (tab = null) =>
    openProfileModal(async (user) => {
      await loadLiveCatalog(user.city, user, activeFilter, "", 0);
    }, tab);

  document.getElementById("landing-login-btn")?.addEventListener("click", () => openProfileWithTab("login"));
  document.getElementById("landing-start-login-btn")?.addEventListener("click", () => openProfileWithTab("login"));
  document.getElementById("landing-register-btn")?.addEventListener("click", () => openProfileWithTab("register"));
  document.getElementById("landing-eval-btn")?.addEventListener("click", () => openProfileWithTab("eval"));

  document.getElementById("desktop-profile-btn")?.addEventListener("click", () => openProfileWithTab());
  document.getElementById("desktop-city-btn")?.addEventListener("click", () => openProfileWithTab());
  document.getElementById("mobile-city-btn")?.addEventListener("click", () => openProfileWithTab());
  document.getElementById("desktop-cart-btn")?.addEventListener("click", openCartDrawer);
  document.getElementById("mobile-cart-btn")?.addEventListener("click", openCartDrawer);

  document.getElementById("restaurant-filter-btn")?.addEventListener("click", async () => {
    const q = document.getElementById("restaurant-filter-input")?.value || "";
    await loadLiveCatalog(getState().city, getState().user, activeFilter, q, 0).catch(() => {});
  });

  document.getElementById("refresh-orders-btn")?.addEventListener("click", async () => {
    if (getState().token) await listOrders().catch(() => {});
  });

  document.getElementById("orders-back-home-btn")?.addEventListener("click", () => {
    handleNavigation("home");
  });

  try {
    const healthResp = await fetch("/health").catch(() => null);
    if (healthResp?.ok) {
      const health = await healthResp.json().catch(() => null);
      setState({ allowManualOrderAdvance: health?.environment !== "production" });
    }
    const user = await fetchMe();
    if (user) {
      await fetchCart().catch(() => {});
      await listOrders().catch(() => {});
      await loadLiveCatalog(user.city, user, activeFilter, "", 0);
    }
  } catch {
    // Unauthenticated visitors stay on landing view cleanly
  }
}

window.addEventListener("DOMContentLoaded", bootstrap);
