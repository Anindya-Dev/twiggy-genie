/**
 * Neo-Brutalist Profile Onboarding Modal (POST /api/eval/token + Logout).
 */

import { createEvalProfile, logout } from "../api/auth.js";
import { fetchCart } from "../api/cart.js";
import { listOrders } from "../api/orders.js";
import { getState } from "../state.js";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS = [
  { value: "veg", label: "Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-Vegetarian" },
];

export function openProfileModal(onProfileSaved) {
  const backdrop = document.getElementById("profile-modal-backdrop");
  if (!backdrop) return;
  renderProfileModal(backdrop, onProfileSaved);
  backdrop.classList.remove("hidden");
}

export function closeProfileModal() {
  document.getElementById("profile-modal-backdrop")?.classList.add("hidden");
}

function renderProfileModal(backdrop, onProfileSaved) {
  const { user, city } = getState();
  backdrop.replaceChildren();

  const card = document.createElement("div");
  card.className = "modal-card";
  card.setAttribute("role", "dialog");
  card.setAttribute("aria-label", "Evaluation Profile");

  const header = document.createElement("div");
  header.className = "section-header";
  const h2 = document.createElement("h2");
  h2.className = "section-title";
  h2.textContent = user ? "Active Profile" : "Set Evaluation Profile";
  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn-secondary";
  closeBtn.textContent = "Close";
  closeBtn.addEventListener("click", closeProfileModal);
  header.append(h2, closeBtn);
  card.appendChild(header);

  const errorBox = document.createElement("div");
  errorBox.className = "alert-banner";
  errorBox.style.display = "none";
  card.appendChild(errorBox);

  if (user) {
    const info = document.createElement("div");
    info.className = "surface-card";
    info.style.marginBottom = "1rem";
    const lines = [
      `Diet: ${user.diet}`,
      `City: ${user.city}`,
      `Allergens: ${user.allergens?.length ? user.allergens.join(", ") : "None"}`,
      `Budget: ${user.budget ? `₹${user.budget}` : "No limit"}`,
    ];
    for (const line of lines) {
      const p = document.createElement("p");
      p.style.margin = "0.25rem 0";
      p.textContent = line;
      info.appendChild(p);
    }
    card.appendChild(info);

    const signOutBtn = document.createElement("button");
    signOutBtn.type = "button";
    signOutBtn.className = "btn-danger";
    signOutBtn.textContent = "Sign Out & Clear Session";
    signOutBtn.addEventListener("click", () => {
      logout();
      closeProfileModal();
    });
    card.appendChild(signOutBtn);
    backdrop.appendChild(card);
    return;
  }

  const form = document.createElement("form");

  // Diet
  const dietField = document.createElement("div");
  dietField.className = "form-field";
  const dietLabel = document.createElement("label");
  dietLabel.className = "form-label";
  dietLabel.textContent = "Dietary Preference";
  const dietSelect = document.createElement("select");
  dietSelect.className = "form-select";
  dietSelect.id = "profile-diet-select";
  for (const d of DIETS) {
    const opt = document.createElement("option");
    opt.value = d.value;
    opt.textContent = d.label;
    dietSelect.appendChild(opt);
  }
  dietField.append(dietLabel, dietSelect);

  // City
  const cityField = document.createElement("div");
  cityField.className = "form-field";
  const cityLabel = document.createElement("label");
  cityLabel.className = "form-label";
  cityLabel.textContent = "City";
  const citySelect = document.createElement("select");
  citySelect.className = "form-select";
  citySelect.id = "profile-city-select";
  for (const c of CITIES) {
    const opt = document.createElement("option");
    opt.value = c;
    opt.textContent = c;
    if (c === city) opt.selected = true;
    citySelect.appendChild(opt);
  }
  cityField.append(cityLabel, citySelect);

  // Allergens
  const allergenField = document.createElement("div");
  allergenField.className = "form-field";
  const allergenLabel = document.createElement("label");
  allergenLabel.className = "form-label";
  allergenLabel.textContent = "Allergens (comma-separated, e.g. peanut, dairy, shellfish)";
  const allergenInput = document.createElement("input");
  allergenInput.type = "text";
  allergenInput.className = "form-input";
  allergenInput.id = "profile-allergens-input";
  allergenInput.placeholder = "peanut, dairy";
  allergenField.append(allergenLabel, allergenInput);

  // Budget
  const budgetField = document.createElement("div");
  budgetField.className = "form-field";
  const budgetLabel = document.createElement("label");
  budgetLabel.className = "form-label";
  budgetLabel.textContent = "Max Order Budget in ₹ (optional)";
  const budgetInput = document.createElement("input");
  budgetInput.type = "number";
  budgetInput.min = "1";
  budgetInput.className = "form-input";
  budgetInput.id = "profile-budget-input";
  budgetInput.placeholder = "e.g. 500";
  budgetField.append(budgetLabel, budgetInput);

  const submitBtn = document.createElement("button");
  submitBtn.type = "submit";
  submitBtn.className = "btn-lime";
  submitBtn.textContent = "Create Evaluation Profile";

  form.append(dietField, cityField, allergenField, budgetField, submitBtn);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorBox.style.display = "none";
    const budgetVal = budgetInput.value.trim();
    if (budgetVal && Number(budgetVal) <= 0) {
      errorBox.textContent = "Budget must be greater than ₹0.";
      errorBox.style.display = "block";
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Creating...";
    try {
      const allergens = allergenInput.value
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await createEvalProfile({
        diet: dietSelect.value,
        city: citySelect.value,
        allergens,
        budget: budgetVal ? Number(budgetVal) : null,
      });
      await fetchCart().catch(() => {});
      await listOrders().catch(() => {});
      closeProfileModal();
      if (onProfileSaved) await onProfileSaved(res.user);
    } catch (err) {
      errorBox.textContent = err.message;
      errorBox.style.display = "block";
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Create Evaluation Profile";
    }
  });

  card.appendChild(form);
  backdrop.appendChild(card);
}

