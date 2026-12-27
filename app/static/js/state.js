/**
 * Centralized reactive application state for Twiggy Genie.
 * Note: Token is persisted only in sessionStorage (never localStorage or URLs).
 */

const TOKEN_STORAGE_KEY = "twiggy_access_token";

function readStoredToken() {
  try {
    return typeof sessionStorage !== "undefined"
      ? sessionStorage.getItem(TOKEN_STORAGE_KEY)
      : null;
  } catch {
    return null;
  }
}

function writeStoredToken(token) {
  try {
    if (typeof sessionStorage === "undefined") return;
    if (token) {
      sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

const initialState = {
  token: readStoredToken(),
  user: null,
  city: "Bengaluru",
  activeCategory: "all",
  restaurants: [],
  restaurantPage: 0,
  restaurantPageSize: 6,
  hasMoreRestaurants: false,
  totalRestaurants: 0,
  selectedRestaurant: null,
  menu: null,
  geniePicks: [],
  cart: null,
  confirmation: null,
  orders: [],
  activeOrder: null,
  allowManualOrderAdvance: false,
  chatMessages: [],
  agentActivity: [],
  geniePanelOpen: false,
  isStreaming: false,
  lastError: null,
};

let state = { ...initialState };
const listeners = new Set();

export function getState() {
  return state;
}

export function setState(patch) {
  state = { ...state, ...patch };
  for (const listener of listeners) {
    listener(state);
  }
}

export function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function setAuthSession(token, user) {
  writeStoredToken(token);
  setState({
    token,
    user,
    city: user?.city || state.city,
    lastError: null,
  });
}

export function clearAuthSession() {
  writeStoredToken(null);
  setState({
    token: null,
    user: null,
    cart: null,
    confirmation: null,
    orders: [],
    activeOrder: null,
    geniePicks: [],
    chatMessages: [],
    agentActivity: [],
    isStreaming: false,
  });
}

