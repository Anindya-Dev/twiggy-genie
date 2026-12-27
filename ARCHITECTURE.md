# Twiggy Genie — Architecture Overview

## 1. System Architecture (Modular Monolith)

Twiggy Genie is a **Modular Monolith** built on FastAPI, SQLAlchemy (async), and Pydantic v2. All three entrypoints — the **REST Commerce API**, the **Streamable HTTP MCP Server (`/mcp`)**, and the **AI Genie Agent (`/api/v1/agent/chat/stream`)** — delegate to the exact same backend service layer so business rules and security policies are never duplicated.

```text
┌───────────────────────────┐   ┌──────────────────────────────┐
│  Light Food-Commerce PWA  │   │  External MCP Client         │
│  (Vanilla JS + SSE + SW)  │   │  (Claude / Cursor / Inspector)│
└─────────────┬─────────────┘   └──────────────┬───────────────┘
              │ HTTP / SSE                     │ Streamable HTTP (POST /mcp)
              ▼                                ▼
┌──────────────────────────────────────────────────────────────┐
│                     FastAPI Application                      │
│  REST Routers (/api/v1/*, /api/eval/token)   MCP Dispatcher  │
│  AI Genie Agent (Groq Tool-Calling + Deterministic Fallback) │
└─────────────────────────────┬────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────┐
│                    Shared Business Services                  │
│  AuthService │ CatalogService │ EtaService │ PolicyService   │
│  CartService │ ConfirmationService         │ OrderService    │
└─────────────────────────────┬────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────┐
│         PostgreSQL (Prod) / SQLite (Dev & CI) + Alembic      │
└──────────────────────────────────────────────────────────────┘
```

## 2. Directory Structure

```text
app/
├── core/       # Settings (pydantic-settings), structured logging, domain exceptions, JWT/bcrypt security
├── db/         # Async SQLAlchemy engine, session dependency, idempotent CSV catalog seeder
├── models/     # Normalized ORM models (Restaurant, Dish, User, Cart, CartItem, Order, OrderItem, OrderConfirmation)
├── schemas/    # Pydantic v2 API contracts & diet normalization (veg, jain, eggetarian, nonveg)
├── services/   # Single source of truth for auth, catalog, Haversine ETA, policies, cart, confirmation, orders
├── api/        # FastAPI HTTP & SSE routers
├── mcp/        # Streamable HTTP MCP server exposing 8 official tools (+ 2 helper tools)
├── agent/      # Hybrid Groq LLM tool-calling + deterministic fallback + prompt-injection sanitizer
└── static/     # Zero-build-pipeline responsive PWA (HTML5, CSS3, ES Modules, Service Worker)
```

## 3. Data Model (8 Normalized Tables)

| Table | Purpose | Key Constraints |
|---|---|---|
| `restaurants` | 120 seeded restaurants (`R001`–`R120`) | `price_band` in `1..4`, `rating` in `0..5` |
| `dishes` | 3,000 seeded dishes (`D0001`–`D3000`) | FK `restaurant_id`, `price > 0`, `prep_minutes > 0`, `spice_level` in `1..5` |
| `users` | Registered & eval users with dietary/allergen profiles | Unique `email` |
| `carts` | One active cart per user | Unique `user_id`, `version` for optimistic concurrency (`409`) |
| `cart_items` | Line items inside a cart (dynamic pricing) | Unique `(cart_id, dish_id)`, `quantity > 0` |
| `orders` | Placed orders with lifecycle state machine | Unique `idempotency_key`, `total_amount > 0` |
| `order_items` | Immutable price/name snapshots at checkout | FK `orders.id`, `dishes.id` |
| `order_confirmations` | Single-use, 10-min expiring confirmation tokens | Bound to `user_id` + SHA-256 `cart_snapshot_hash`, `is_used` |

## 4. Key Engineering Decisions & Trade-offs

- **Modular Monolith vs. Microservices:** Chosen so cart, confirmation consumption, and order creation execute inside a single ACID database transaction without distributed sagas.
- **Server-Side Confirmation & Guardrails:** `PolicyService` enforces diet, allergens, budget, and open-restaurant rules in backend code; `ConfirmationService` mints cryptographically random (`secrets.token_urlsafe(32)`), single-use, cart-hash-bound confirmation IDs and enforces extra confirmation above ₹2,000 (`requires_high_value_reconfirm`). The LLM never has a `place_order` tool.
- **Hybrid Agent (Groq Tool-Calling + Deterministic Fallback):** Uses Groq (`GROQ_API_KEY`) for natural-language tool calling when available, and automatically falls back to a deterministic scorer + `difflib` typo-tolerant planner when offline or rate-limited (`HTTP 429`).
- **Zero-Build PWA:** Vanilla ES Modules + Service Worker (`twiggy-genie-shell-v13`) served directly by FastAPI with `Cache-Control: no-cache` on static shell assets and strict exclusion of `/api/*`, `/mcp`, and `Authorization` headers from Service Worker caching.

