# MCP Server Setup (Streamable HTTP)

Twiggy Genie exposes an MCP Streamable HTTP JSON-RPC 2.0 server at **`POST /mcp`**.

## 1. Transport & Authentication

- **Endpoint:** `http://localhost:8000/mcp`
- **Protocol:** MCP Streamable HTTP (`2025-03-26`)
- **Headers:**
  - `Content-Type: application/json`
  - `Accept: application/json` or `Accept: text/event-stream`
  - `Authorization: Bearer <JWT>` (required for `tools/call`; obtain via `/api/v1/auth/login` or `/api/eval/token`)

## 2. Exposed Tools

1. `search_restaurants` — Search restaurants by city, cuisine, query, open status, price band, rating.
2. `get_menu` — Fetch restaurant menu filtered by diet, allergens, spice, price, ETA (sanitizes untrusted `description` fields).
3. `add_to_cart` — Add dish to user's cart (enforces `PolicyService` + optimistic `expected_version`).
4. `view_cart` — View current cart and dynamic totals.
5. `preview_order` — Validate cart policies and mint single-use, expiring `confirmation_id` (`requires_high_value_reconfirm` above ₹2,000).
6. `place_order` — Place order using `confirmation_id` + `idempotency_key` (and `high_value_confirmed` if > ₹2,000).
7. `track_order` — Read-only order status lookup.
8. `cancel_order` — Cancel an order in `PLACED` or `CONFIRMED` state.
9. `update_cart_item` — Update dish quantity (`0` removes).
10. `clear_cart` — Clear all cart items.

## 3. Example `tools/call` Request

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "get_menu",
    "arguments": {"restaurant_id": "R001", "diet": "veg"}
  }
}
```

