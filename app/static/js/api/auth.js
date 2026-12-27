/**
 * Authentication and evaluation profile API integration.
 */

import { clearAuthSession, getState, setAuthSession } from "../state.js";
import { apiRequest } from "./client.js";

export async function createEvalProfile(profile) {
  const payload = {
    diet: profile.diet || "veg",
    allergens: Array.isArray(profile.allergens) ? profile.allergens : [],
    city: profile.city || "Bengaluru",
    address: profile.address || "",
    budget: profile.budget ? Number(profile.budget) : null,
    full_name: profile.full_name || "Eval User",
  };
  const data = await apiRequest("/api/eval/token", {
    method: "POST",
    body: payload,
  });
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function login(email, password) {
  const data = await apiRequest("/api/v1/auth/login", {
    method: "POST",
    body: { email, password },
  });
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function register(payload) {
  const data = await apiRequest("/api/v1/auth/register", {
    method: "POST",
    body: payload,
  });
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function fetchMe() {
  const { token } = getState();
  if (!token) return null;
  const user = await apiRequest("/api/v1/auth/me", { method: "GET" });
  setAuthSession(token, user);
  return user;
}

export async function updateProfile(patch) {
  const { token } = getState();
  if (!token) return null;
  const user = await apiRequest("/api/v1/auth/me", {
    method: "PATCH",
    body: patch,
  });
  setAuthSession(token, user);
  return user;
}

export function logout() {
  clearAuthSession();
}

