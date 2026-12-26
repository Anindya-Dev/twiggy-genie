/**
 * Base HTTP client for Twiggy Genie REST APIs.
 * Attaches Bearer JWT from state, parses domain errors, and handles 401 cleanly.
 */

import { clearAuthSession, getState, setState } from "../state.js";

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export async function apiRequest(path, options = {}) {
  const { token } = getState();
  const headers = new Headers(options.headers || {});

  if (options.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(path, {
    ...options,
    headers,
    body:
      options.body !== undefined && typeof options.body !== "string"
        ? JSON.stringify(options.body)
        : options.body,
  });

  if (response.status === 401) {
    clearAuthSession();
  }

  const contentType = response.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const data = isJson ? await response.json() : await response.text();

  if (!response.ok) {
    const code = data?.error?.code || `http_${response.status}`;
    const message =
      data?.error?.message ||
      (typeof data?.detail === "string" ? data.detail : `Request failed (${response.status})`);
    const err = new ApiError(response.status, code, message);
    setState({ lastError: { code: err.code, message: err.message } });
    throw err;
  }

  setState({ lastError: null });
  return data;
}

