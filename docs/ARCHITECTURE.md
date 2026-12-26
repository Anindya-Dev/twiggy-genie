# Architecture Overview

## System Style: Modular Monolith

Twiggy Genie is organized as a modular monolith with strict layer boundaries:

```text
app/
├── core/       # Configuration (pydantic-settings), structured logging, exceptions
├── db/         # Async SQLAlchemy engine, session dependency, idempotent seeder
├── models/     # Normalized ORM models (Catalog, User, Cart, Order, Confirmation)
├── schemas/    # Pydantic v2 API contracts (auth, catalog, commerce)
├── services/   # Shared business logic (AuthService, CatalogService, CartService, OrderService, ETA)
├── api/        # FastAPI HTTP/SSE routers (/api/v1/auth, /api/eval, /api/v1/restaurants, /api/v1/cart, /api/v1/orders, /api/v1/agent)
├── mcp/        # MCP Streamable HTTP server (POST /mcp) wrapping app/services/
└── agent/      # Agent orchestration, SSE streaming, and prompt-injection sanitizer
```

## Database Schema (Sprint 1)

| Table | Purpose | Key Constraints |
|---|---|---|
| `restaurants` | 120 seeded restaurants (`R001`–`R120`) | `price_band` in 1..4, `rating` in 0..5 |
| `dishes` | 3,000 seeded dishes (`D0001`–`D3000`) | FK to `restaurants.id`, `price > 0`, `prep_minutes > 0`, `spice_level` in 1..5 |
| `users` | Registered users and dietary/allergen profiles | Unique `email` |
| `carts` | One active cart per user | Unique `user_id`, `version` for optimistic concurrency |
| `cart_items` | Line items inside a cart | Unique `(cart_id, dish_id)`, `quantity > 0` |
| `orders` | Placed orders with state machine status | Unique `idempotency_key`, `total_amount > 0` |
| `order_items` | Immutable price/name snapshots at order time | FK to `orders.id` and `dishes.id` |
| `order_confirmations` | Single-use expiring confirmation tokens | Bound to `cart_snapshot_hash`, `expires_at`, `is_used` |

