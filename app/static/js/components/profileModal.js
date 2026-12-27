/**
 * Neo-Brutalist Auth & Profile Modal:
 * - Sign In (/api/v1/auth/login)
 * - Register (/api/v1/auth/register — lightweight: Name, Email, Password only)
 * - Quick Eval Profile (/api/eval/token)
 * - In-app Preferences Editor (PATCH /api/v1/auth/me) when logged in
 */

import { createEvalProfile, login, logout, register, updateProfile } from "../api/auth.js";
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

let activeAuthTab = "login"; // login | register | eval

export function setAuthTab(tab) {
  if (["login", "register", "eval"].includes(tab)) {
    activeAuthTab = tab;
  }
}

export function openProfileModal(onProfileSaved, tab = null) {
  if (tab) setAuthTab(tab);
  const backdrop = document.getElementById("profile-modal-backdrop");
  if (!backdrop) return;
  renderProfileModal(backdrop, onProfileSaved);
  backdrop.classList.remove("hidden");
}

export function closeProfileModal() {
  document.getElementById("profile-modal-backdrop")?.classList.add("hidden");
}

function makeField(labelText, inputEl) {
  const field = document.createElement("div");
  field.className = "form-field";
  const label = document.createElement("label");
  label.className = "form-label";
  label.textContent = labelText;
  field.append(label, inputEl);
  return field;
}

function makeSelect(id, options, selectedValue) {
  const select = document.createElement("select");
  select.className = "form-select";
  select.id = id;
  for (const optData of options) {
    const opt = document.createElement("option");
    opt.value = typeof optData === "string" ? optData : optData.value;
    opt.textContent = typeof optData === "string" ? optData : optData.label;
    if (opt.value === selectedValue) opt.selected = true;
    select.appendChild(opt);
  }
  return select;
}

function makeInput(id, type, placeholder, required = false, value = "") {
  const input = document.createElement("input");
  input.type = type;
  input.className = "form-input";
  input.id = id;
  if (placeholder) input.placeholder = placeholder;
  if (required) input.required = true;
  if (value !== undefined && value !== null) input.value = String(value);
  return input;
}

async function completeAuthFlow(user, onProfileSaved) {
  await fetchCart().catch(() => {});
  await listOrders().catch(() => {});
  closeProfileModal();
  if (onProfileSaved) await onProfileSaved(user);
}

function renderProfileModal(backdrop, onProfileSaved) {
  const { user, city } = getState();
  backdrop.replaceChildren();

  const card = document.createElement("div");
  card.className = "modal-card";
  card.setAttribute("role", "dialog");
  card.setAttribute("aria-label", "Account and Profile");

  const header = document.createElement("div");
  header.className = "section-header";
  const h2 = document.createElement("h2");
  h2.className = "section-title";
  h2.textContent = user ? `${user.full_name} — Preferences` : "Sign In or Create Account";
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

  // Logged-in Preferences Editor
  if (user) {
    const form = document.createElement("form");
    const dietSelect = makeSelect("edit-diet-select", DIETS, user.diet);
    const citySelect = makeSelect("edit-city-select", CITIES, user.city);
    const addrInput = makeInput("edit-address-input", "text", "Street, Area", false, user.address || "");
    const allergenInput = makeInput(
      "edit-allergens-input",
      "text",
      "peanut, dairy, shellfish",
      false,
      (user.allergens || []).join(", ")
    );
    const budgetInput = makeInput(
      "edit-budget-input",
      "number",
      "Leave blank for no limit",
      false,
      user.budget ? String(user.budget) : ""
    );
    budgetInput.min = "1";

    const btnRow = document.createElement("div");
    btnRow.style.display = "flex";
    btnRow.style.flexWrap = "wrap";
    btnRow.style.gap = "0.65rem";
    btnRow.style.marginTop = "0.5rem";

    const saveBtn = document.createElement("button");
    saveBtn.type = "submit";
    saveBtn.className = "btn-primary";
    saveBtn.textContent = "Save Preferences";

    const signOutBtn = document.createElement("button");
    signOutBtn.type = "button";
    signOutBtn.className = "btn-danger";
    signOutBtn.textContent = "Sign Out";
    signOutBtn.addEventListener("click", () => {
      activeAuthTab = "login";
      logout();
      closeProfileModal();
    });

    btnRow.append(saveBtn, signOutBtn);
    form.append(
      makeField("Dietary Preference", dietSelect),
      makeField("City", citySelect),
      makeField("Delivery Address", addrInput),
      makeField("Allergens (comma-separated)", allergenInput),
      makeField("Max Order Budget in ₹ (optional)", budgetInput),
      btnRow
    );

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.style.display = "none";
      const budgetVal = budgetInput.value.trim();
      saveBtn.disabled = true;
      saveBtn.textContent = "Saving...";
      try {
        const allergens = allergenInput.value
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
        const updated = await updateProfile({
          diet: dietSelect.value,
          city: citySelect.value,
          address: addrInput.value.trim(),
          allergens,
          budget: budgetVal ? Number(budgetVal) : null,
          clear_budget: !budgetVal,
        });
        closeProfileModal();
        if (onProfileSaved) await onProfileSaved(updated);
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.style.display = "block";
      } finally {
        saveBtn.disabled = false;
        saveBtn.textContent = "Save Preferences";
      }
    });

    card.appendChild(form);
    backdrop.appendChild(card);
    return;
  }

  // Auth mode tabs
  const tabs = document.createElement("div");
  tabs.className = "auth-tabs";
  for (const tab of [
    { id: "login", label: "Sign In" },
    { id: "register", label: "Register" },
    { id: "eval", label: "Quick Eval Profile" },
  ]) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = activeAuthTab === tab.id ? "auth-tab is-active" : "auth-tab";
    btn.textContent = tab.label;
    btn.addEventListener("click", () => {
      activeAuthTab = tab.id;
      renderProfileModal(backdrop, onProfileSaved);
    });
    tabs.appendChild(btn);
  }
  card.appendChild(tabs);

  const form = document.createElement("form");

  if (activeAuthTab === "login") {
    const emailInput = makeInput("login-email-input", "email", "you@example.com", true);
    const pwInput = makeInput("login-password-input", "password", "Enter your password", true);
    const submitBtn = document.createElement("button");
    submitBtn.type = "submit";
    submitBtn.className = "btn-primary";
    submitBtn.textContent = "Sign In";

    form.append(makeField("Email", emailInput), makeField("Password", pwInput), submitBtn);

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.style.display = "none";
      submitBtn.disabled = true;
      submitBtn.textContent = "Signing in...";
      try {
        const res = await login(emailInput.value.trim(), pwInput.value);
        await completeAuthFlow(res.user, onProfileSaved);
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.style.display = "block";
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Sign In";
      }
    });
  } else if (activeAuthTab === "register") {
    // Lightweight registration: Name, Email, Password only (diet/city/allergens editable inside!)
    const nameInput = makeInput("reg-name-input", "text", "Full Name", true);
    const emailInput = makeInput("reg-email-input", "email", "you@example.com", true);
    const pwInput = makeInput("reg-password-input", "password", "Min 8 characters", true);
    pwInput.minLength = 8;

    const submitBtn = document.createElement("button");
    submitBtn.type = "submit";
    submitBtn.className = "btn-primary";
    submitBtn.textContent = "Create Account";

    form.append(
      makeField("Full Name", nameInput),
      makeField("Email", emailInput),
      makeField("Password (min 8 chars)", pwInput),
      submitBtn
    );

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.style.display = "none";
      submitBtn.disabled = true;
      submitBtn.textContent = "Creating account...";
      try {
        const res = await register({
          full_name: nameInput.value.trim(),
          email: emailInput.value.trim(),
          password: pwInput.value,
          diet: "veg",
          city,
          address: "",
          allergens: [],
        });
        await completeAuthFlow(res.user, onProfileSaved);
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.style.display = "block";
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Create Account";
      }
    });
  } else {
    const dietSelect = makeSelect("profile-diet-select", DIETS, "veg");
    const citySelect = makeSelect("profile-city-select", CITIES, city);
    const allergenInput = makeInput("profile-allergens-input", "text", "peanut, dairy");
    const budgetInput = makeInput("profile-budget-input", "number", "e.g. 500");
    budgetInput.min = "1";

    const submitBtn = document.createElement("button");
    submitBtn.type = "submit";
    submitBtn.className = "btn-primary";
    submitBtn.textContent = "Create Evaluation Profile";

    form.append(
      makeField("Dietary Preference", dietSelect),
      makeField("City", citySelect),
      makeField("Allergens (comma-separated)", allergenInput),
      makeField("Max Order Budget in ₹ (optional)", budgetInput),
      submitBtn
    );

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.style.display = "none";
      const budgetVal = budgetInput.value.trim();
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
        await completeAuthFlow(res.user, onProfileSaved);
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.style.display = "block";
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Create Evaluation Profile";
      }
    });
  }

  card.appendChild(form);
  backdrop.appendChild(card);
}
