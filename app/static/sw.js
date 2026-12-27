/* Twiggy Genie Service Worker v3 — Static Shell Only (Zero Auth/API Caching) */
const CACHE_NAME = "twiggy-genie-shell-v15";
const STATIC_ASSETS = [
  "/",
  "/offline.html",
  "/manifest.json",
  "/static/css/tokens.css",
  "/static/css/layout.css",
  "/static/css/components.css",
  "/static/icons/icon.svg",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
  "/static/icons/icon-maskable-512.png",
  "/static/images/dosa.svg",
  "/static/images/biryani.svg",
  "/static/images/curry.svg",
  "/static/images/noodles.svg",
  "/static/images/dessert.svg",
  "/static/images/chaat.svg",
  "/static/images/plate.svg",
  "/static/images/hero-food.svg",
  "/static/js/state.js",
  "/static/js/main.js",
  "/static/js/api/client.js",
  "/static/js/api/auth.js",
  "/static/js/api/catalog.js",
  "/static/js/api/cart.js",
  "/static/js/api/orders.js",
  "/static/js/api/agent.js",
  "/static/js/components/foodMedia.js",
  "/static/js/components/profileModal.js",
  "/static/js/components/restaurants.js",
  "/static/js/components/menuModal.js",
  "/static/js/components/cartDrawer.js",
  "/static/js/components/checkoutModal.js",
  "/static/js/components/ordersView.js"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      Promise.allSettled(STATIC_ASSETS.map((asset) => cache.add(asset)))
    )
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k.startsWith("twiggy-genie-") && k !== CACHE_NAME)
          .map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // SECURITY: Never cache non-GET, API, MCP, or authenticated requests
  if (
    request.method !== "GET" ||
    url.origin !== self.location.origin ||
    url.pathname.startsWith("/api/") ||
    url.pathname.startsWith("/mcp") ||
    request.headers.has("Authorization")
  ) {
    return;
  }

  // Network-first for navigation & static shell so deployments never serve stale code
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request).catch(() => caches.match("/offline.html"))
    );
    return;
  }

  event.respondWith(
    fetch(request, { cache: "no-cache" })
      .then((networkResp) => {
        if (networkResp.ok) {
          const copy = networkResp.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
        }
        return networkResp;
      })
      .catch(() => caches.match(request))
  );
});
