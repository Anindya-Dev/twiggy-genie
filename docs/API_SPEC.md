# Twiggy Genie API Specification

Base URL: `http://localhost:8000`

All errors return a uniform JSON envelope:
```json
{"error": {"code": "<error_code>", "message": "<human_readable_message>"}}
```

---

## 1. System
- **`GET /health`** — Verifies live DB connectivity (`SELECT 1`). Returns `{"status": "healthy", "database": "connected", "version": "0.1.0"}`.

## 2. Authentication & Evaluation
- **`POST /api/v1/auth/register`** — Register user (`email`, `password`, `full_name`, `diet`, `allergens`, `city`, `address`, `budget`). Returns `201` with `TokenResponse`.
- **`POST /api/v1/auth/login`** — Authenticate with `email` and `password`. Returns `200` with `TokenResponse`.
- **`GET /api/v1/auth/me`** *(Bearer JWT)* — Returns authenticated user's `UserProfileResponse`.
- **`PATCH /api/v1/auth/me`** *(Bearer JWT)* — Updates authenticated user's `diet`, `allergens`, `city`, `address`, and `budget` (`UpdateProfileRequest`), returning `UserProfileResponse`.
- **`GET /api/v1/auth/users/{user_id}`** *(Bearer JWT)* — Returns profile only if `current_user.id == user_id` (`403` otherwise).
- **`POST /api/eval/token`** — Provisions a fresh evaluation user with full profile (`veg`, `jain`, `eggetarian`, `nonveg`, `allergens`, `city`, `address`, `budget`) and returns `201` with a genuine `TokenResponse`.

## 3. Catalog (Dynamic DB Queries & Haversine ETA)
- **`GET /api/v1/restaurants`** — Query params: `city`, `cuisine`, `query`, `is_open`, `price_band` (`1..4`), `min_rating` (`0..5`), `limit`, `offset`.
- **`GET /api/v1/restaurants/{restaurant_id}`** — Returns `RestaurantResponse` (`404` if missing).
- **`GET /api/v1/restaurants/{restaurant_id}/menu`** — Query params: `diet`, `exclude_allergens` (repeatable), `max_spice_level` (`0..5`), `max_price`, `max_eta_minutes`, `query`.

## 4. Cart *(Bearer JWT Required)*
- **`GET /api/v1/cart`** — Returns active cart with dynamic `subtotal`, `total_items`, and `version`.
- **`POST /api/v1/cart/items`** — Body: `{"dish_id": "...", "quantity": 1, "expected_version": null}`. Enforces open restaurant, single-restaurant rule, diet, allergens, budget, and optimistic concurrency (`409`).
- **`PATCH /api/v1/cart/items/{dish_id}`** — Body: `{"quantity": 2, "expected_version": null}` (`0` removes item).
- **`DELETE /api/v1/cart`** — Clears cart (optional `expected_version` query param).

## 5. Orders *(Bearer JWT Required)*
- **`POST /api/v1/orders/confirm`** — Validates policies and returns `OrderConfirmationResponse` (`confirmation_id`, `total_amount`, `requires_high_value_reconfirm`, `expires_at`).
- **`POST /api/v1/orders`** — Body: `{"idempotency_key": "...", "confirmation_id": "...", "high_value_confirmed": false}`. Consumes confirmation atomically, snapshots `OrderItem`s, clears cart, returns `201` `OrderResponse`.
- **`GET /api/v1/orders`** — Lists authenticated user's orders.
- **`GET /api/v1/orders/{order_id}`** — Returns order (`403` for other users).
- **`POST /api/v1/orders/{order_id}/advance`** — Deterministic FSM transition (`PLACED -> CONFIRMED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`, or `CANCELLED` from `PLACED`/`CONFIRMED`).

## 6. Agent & MCP
- **`POST /api/v1/agent/chat`** *(Bearer JWT)* — Body: `{"message": "..."}`. Returns `AgentChatResponse`.
- **`POST /api/v1/agent/chat/stream`** *(Bearer JWT)* — SSE stream (`status`, `tool_call`, `message`, `done`).
- **`POST /mcp`** — MCP Streamable HTTP JSON-RPC 2.0 endpoint (`initialize`, `notifications/initialized`, `tools/list`, `tools/call`).

