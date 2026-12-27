# Engineering Learning Log

This document records the core engineering concepts implemented in Twiggy Genie, how they work internally, and why they were chosen.

---

## Sprint 1: Foundation

### 1. FastAPI Dependency Injection (`Depends`)

1. **Technical Concept:** Inversion of Control (IoC) via FastAPI's `Depends()` system for request-scoped resources.
2. **What Was Implemented:** `get_db()` in `app/db/session.py` yields an `AsyncSession` per HTTP request and closes it in a `finally` block; `GET /health` in `app/main.py` declares `db: AsyncSession = Depends(get_db)`.
3. **Why It Was Necessary:** Database sessions must never be shared globally across concurrent async requests, and tests need to swap the production database for an isolated test database without modifying route code.
4. **How It Works Internally:** FastAPI inspects the route signature, resolves `get_db` before calling the handler, enters the async generator, passes the yielded `AsyncSession`, and resumes the generator's `finally` block after the response is sent.
5. **Why Selected Approach Was Preferred:** Clean, declarative, type-safe, and natively supports `app.dependency_overrides[get_db]` in `tests/conftest.py`.
6. **Alternatives Considered:** Creating `AsyncSessionLocal()` manually inside every route or using global middleware-bound contextvars.
7. **Advantages & Disadvantages:** Advantage: automatic cleanup and trivial test mocking. Disadvantage: FastAPI-specific, so non-HTTP entrypoints (CLI seeder, MCP server) must manage sessions via `async with AsyncSessionLocal()`.
8. **Potential Failure Scenarios:** Forgetting `finally: await session.close()` leaks connections under load; sharing one session across `asyncio.gather()` tasks causes race errors.
9. **Security Implications:** Ensures each request gets a clean session state without leaked transaction data from previous users.
10. **Practical Example:** In `tests/conftest.py`, `app.dependency_overrides[get_db] = _override_get_db` redirects `/health` to an isolated `tmp_path/test_twiggy.db` SQLite database.

---

### 2. SQLAlchemy 2.0 Async ORM

1. **Technical Concept:** Asynchronous Object-Relational Mapping using `Mapped[T]` annotations and `AsyncSession`.
2. **What Was Implemented:** Typed ORM models in `app/models/catalog.py`, `app/models/user.py`, and `app/models/commerce.py`, plus `create_async_engine` in `app/db/session.py`.
3. **Why It Was Necessary:** FastAPI runs on an async event loop (`uvicorn`). Synchronous DB drivers block the event loop and stall all concurrent requests.
4. **How It Works Internally:** `aiosqlite` (and `asyncpg` in production) runs DB I/O asynchronously while SQLAlchemy compiles ORM expressions into parameterized SQL statements.
5. **Why Selected Approach Was Preferred:** Full type safety with `Mapped[]`, SQL injection protection via bound parameters, and portability between SQLite and PostgreSQL.
6. **Alternatives Considered:** Raw `aiosqlite` SQL strings or synchronous SQLAlchemy with threadpools.
7. **Advantages & Disadvantages:** Advantage: prevents SQL injection and schema drift. Disadvantage: lazy-loading relationships is disallowed in async mode (`MissingGreenlet`), requiring explicit `selectinload`/`joinedload` queries.
8. **Potential Failure Scenarios:** Accessing `cart.items` without eager loading raises `MissingGreenlet`.
9. **Security Implications:** Parameterized queries eliminate classic SQL injection vectors even when user search strings are passed directly into `.ilike()` or `.where()`.
10. **Practical Example:** `Dish` in `app/models/catalog.py` enforces `CheckConstraint("price > 0")` at the database level so negative prices are rejected even if a service bug occurs.

---

### 3. Database Normalization & Snapshot Integrity

1. **Technical Concept:** Third Normal Form (3NF) separation of catalog entities from transactional snapshots.
2. **What Was Implemented:** `restaurants` (1) -> `dishes` (N) -> `cart_items` (N), while `order_items` stores `dish_name` and `unit_price` snapshots alongside `dish_id`.
3. **Why It Was Necessary:** Active carts should reflect live menu prices, whereas placed orders must remain immutable historical records even if a restaurant updates a dish's price or name later.
4. **How It Works Internally:** `CartItem` only stores `dish_id` and `quantity`; `Cart` totals are always computed dynamically from `Dish.price`. When an order is placed, `OrderItem` copies `dish.name` and `dish.price`.
5. **Why Selected Approach Was Preferred:** Prevents both stale cart prices and retroactive corruption of past order receipts.
6. **Alternatives Considered:** Storing prices on `CartItem` (risks stale/manipulated prices) or referencing `Dish.price` for past `OrderItem`s (corrupts order history).
7. **Advantages & Disadvantages:** Advantage: accurate accounting and dynamic pricing. Disadvantage: slight intentional denormalization on `order_items`.
8. **Potential Failure Scenarios:** Deleting a `Dish` referenced by an `OrderItem`—mitigated via `ondelete="RESTRICT"` on `OrderItem.dish_id`.
9. **Security Implications:** Prevents client-side price tampering because `CartItem` never accepts a user-supplied price.
10. **Practical Example:** `OrderItem` in `app/models/commerce.py` defines `dish_name` and `unit_price` with `CheckConstraint("unit_price > 0")`.

---

### 4. Alembic Migrations

1. **Technical Concept:** Version-controlled, reversible database schema evolution.
2. **What Was Implemented:** `alembic.ini`, `alembic/env.py` (configured for async SQLAlchemy and `app.core.config.get_settings().database_url`), and the initial schema migration.
3. **Why It Was Necessary:** `Base.metadata.create_all()` cannot alter existing tables when columns or constraints change in later sprints.
4. **How It Works Internally:** Alembic compares `Base.metadata` against the `alembic_version` table in the database and runs incremental `upgrade()` / `downgrade()` scripts.
5. **Why Selected Approach Was Preferred:** Industry-standard for SQLAlchemy; supports offline SQL generation and online async execution.
6. **Alternatives Considered:** `Base.metadata.create_all()` only (breaks on schema changes) or hand-written SQL migration files.
7. **Advantages & Disadvantages:** Advantage: reproducible schema state across dev, CI, and production. Disadvantage: requires care when altering SQLite constraints (`render_as_batch=True` if needed).
8. **Potential Failure Scenarios:** Forgetting to import a new model in `app/models/__init__.py` causes `alembic revision --autogenerate` to miss the table.
9. **Security Implications:** Ensures production databases receive new `CHECK`, `UNIQUE`, and `FOREIGN KEY` constraints reliably.
10. **Practical Example:** `alembic/env.py` imports `from app.models import *` so all 8 tables are registered on `Base.metadata`.

---

### 5. Configuration Management (`pydantic-settings`)

1. **Technical Concept:** Typed, environment-variable-driven configuration with fail-fast validation.
2. **What Was Implemented:** `Settings` class in `app/core/config.py` and `.env.example` template.
3. **Why It Was Necessary:** Secrets, database URLs, and environment flags must never be hardcoded in source code or committed to Git.
4. **How It Works Internally:** `BaseSettings` reads OS environment variables first, falls back to `.env`, coerces types (`int`, `Path`, `Literal`), and caches the instance via `@lru_cache`.
5. **Why Selected Approach Was Preferred:** Catches missing or malformed configuration at startup rather than at runtime.
6. **Alternatives Considered:** Raw `os.getenv()` calls scattered across modules.
7. **Advantages & Disadvantages:** Advantage: single typed source of truth. Disadvantage: `@lru_cache` requires `get_settings.cache_clear()` if env vars are mutated mid-test.
8. **Potential Failure Scenarios:** Committing `.env` with real API keys—prevented by `.gitignore`.
9. **Security Implications:** Keeps JWT signing keys and LLM API keys out of version control.
10. **Practical Example:** `HIGH_VALUE_ORDER_THRESHOLD=2000` is defined as a configurable setting in `Settings`, avoiding magic numbers in business logic.

---

### 6. JWT Authentication & `bcrypt` Password Hashing

1. **Technical Concept:** Stateless bearer token authentication using signed JSON Web Tokens (`PyJWT`) paired with adaptive salted password hashing (`bcrypt`).
2. **What Was Implemented:** `hash_password`, `verify_password`, `create_access_token`, and `decode_access_token` in `app/core/security.py`, plus `AuthService` in `app/services/auth_service.py` and `get_current_user` in `app/api/deps.py`.
3. **Why It Was Necessary:** The API must verify user identity on every protected request without storing session state in memory, and user passwords must never be stored in plaintext or fast-hash formats (MD5/SHA256).
4. **How It Works Internally:** `bcrypt.hashpw` generates a random per-user salt and applies an expensive key-derivation function. `jwt.encode` signs `{sub, iat, exp, jti}` using HMAC-SHA256 (`HS256`) and `settings.jwt_secret_key`; `jwt.decode` enforces signature validity and `exp`/`iat`/`sub` presence.
5. **Why Selected Approach Was Preferred:** First-party JWT (`ADR-003`) requires zero external SaaS dependencies, works offline in `pytest` and Docker, and integrates directly with `users` profiles.
6. **Alternatives Considered:** Clerk (hosted SaaS) or server-side opaque session cookies in Redis.
7. **Advantages & Disadvantages:** Advantage: stateless horizontal scaling and deterministic testing. Disadvantage: individual JWTs cannot be trivially revoked before `exp` without a token blocklist.
8. **Potential Failure Scenarios:** Using a weak/default `JWT_SECRET_KEY` in production allows token forgery; missing `exp` validation allows indefinite token replay.
9. **Security Implications:** `UserProfileResponse` explicitly omits `hashed_password`; `decode_access_token` rejects expired or tampered tokens with `401 Unauthorized`.
10. **Practical Example:** `tests/integration/test_auth.py` verifies both `token_expired` and `invalid_token` (tampered signature) return HTTP `401`.

---

### 7. Authorization & Per-User Data Isolation

1. **Technical Concept:** Enforcing resource ownership checks after authentication (`401` vs `403`).
2. **What Was Implemented:** `get_user_profile_by_id` in `app/api/auth.py` checks `if current_user.id != user_id: raise AuthorizationError(...)`.
3. **Why It Was Necessary:** Authentication (`401`) only proves *who* the caller is; authorization (`403`) prevents Insecure Direct Object Reference (IDOR) attacks where User A reads or modifies User B's profile, cart, or orders.
4. **How It Works Internally:** `get_current_user` resolves the caller's `User` from the JWT `sub` claim, and the endpoint/service verifies ownership before returning data.
5. **Why Selected Approach Was Preferred:** Explicit ownership checks at the API/service boundary are simple, auditable, and cannot be bypassed by modifying request path parameters.
6. **Alternatives Considered:** Relying on UUIDs being "hard to guess" (security through obscurity—insufficient).
7. **Advantages & Disadvantages:** Advantage: eliminates IDOR vulnerabilities. Disadvantage: must be consistently applied to every user-owned resource (`carts`, `orders`, `confirmations`).
8. **Potential Failure Scenarios:** Forgetting the ownership check on a new endpoint exposes another user's dietary/allergen/address PII.
9. **Security Implications:** Protects user privacy and prevents cross-user cart/order manipulation.
10. **Practical Example:** `test_cross_user_access_prevention` in `tests/integration/test_auth.py` confirms User A requesting User B's `/api/v1/auth/users/{user_b_id}` receives `403 Forbidden`.

---

### 8. Evaluation Token Contract (`POST /api/eval/token`)

1. **Technical Concept:** Automated evaluation harness provisioning endpoint gated by environment configuration.
2. **What Was Implemented:** `POST /api/eval/token` in `app/api/auth.py` backed by `AuthService.create_eval_user_and_token`.
3. **Why It Was Necessary:** Competition evaluation scripts need to spin up fresh isolated users with arbitrary `diet`, `allergens`, `city`, `address`, and `budget` profiles and receive a genuine JWT without manual registration steps.
4. **How It Works Internally:** Generates a unique email (`eval-<uuid>@eval.twiggy.local`), hashes a cryptographic random secret, persists the full `User` row, and mints a real JWT via `create_access_token(user.id)` that passes `get_current_user`.
5. **Why Selected Approach Was Preferred:** Exercises the exact same database persistence and JWT verification path as real users—no mocked auth bypass.
6. **Alternatives Considered:** Hardcoding a static "eval user" or bypassing JWT validation in eval mode (both violate strict security and no-hardcoding rules).
7. **Advantages & Disadvantages:** Advantage: zero auth bypasses; each eval run is isolated. Disadvantage: must be disabled in production (`settings.environment == "production"` or `ENABLE_EVAL_ENDPOINT=false`).
8. **Potential Failure Scenarios:** Leaving `/api/eval/token` enabled in production would allow unauthenticated user creation.
9. **Security Implications:** Explicitly guarded by `if not settings.enable_eval_endpoint or settings.environment == "production": raise AuthorizationError(...)`.
10. **Practical Example:** `tests/integration/test_eval_token.py` tests all 4 diets (`veg`, `egg`, `nonveg`, `jain`), verifies DB persistence of `address`/`budget`, and calls `GET /api/v1/auth/me` with the issued token.

---

### 9. API-Boundary Contract Normalization & Database Portability

1. **Technical Concept:** Canonicalizing external API contract values at the Pydantic boundary while preserving compatibility with underlying dataset schemas and multi-dialect database URLs.
2. **What Was Implemented:** `normalize_diet()` and `ALLOWED_DISH_VEG_TYPES_BY_DIET` in `app/schemas/auth.py` (mapping `"egg"` -> `"eggetarian"` while supporting `veg`, `jain`, `eggetarian`, `nonveg`), plus `normalize_database_url()` in `app/db/session.py` and `alembic/env.py` (mapping `postgres://` / `postgresql://` -> `postgresql+asyncpg://`).
3. **Why It Was Necessary:** External evaluation contracts use `"eggetarian"` while `dishes.json` uses `veg_type="egg"`, and cloud PostgreSQL providers often inject `postgres://` or `postgresql://` URLs without `+asyncpg`.
4. **How It Works Internally:** Pydantic `field_validator(..., mode="before")` normalizes incoming and outgoing `diet` strings deterministically; `create_engine_from_url()` configures SQLite (`check_same_thread=False`, `PRAGMA foreign_keys=ON`) or PostgreSQL (`pool_pre_ping=True`) through one unified factory.
5. **Why Selected Approach Was Preferred:** Keeps internal `User.diet` storage consistent without duplicating database engines or rejecting valid external contract values.
6. **Alternatives Considered:** Rejecting `"egg"` at the API boundary or maintaining separate SQLite vs. PostgreSQL engine modules.
7. **Advantages & Disadvantages:** Advantage: single database engine factory and clean contract compatibility. Disadvantage: requires documenting the `"eggetarian"` <-> `{"veg", "egg"}` mapping for Sprint 2 catalog filtering.
8. **Potential Failure Scenarios:** Forgetting to map `"eggetarian"` to `{"veg", "egg"}` in Sprint 2 dish queries would exclude egg dishes for eggetarians—prevented by centralizing `ALLOWED_DISH_VEG_TYPES_BY_DIET`.
9. **Security Implications:** Strict allowlist validation (`DIET_ALIASES`) rejects unexpected strings with `422 Unprocessable Entity`.
10. **Practical Example:** `test_diet_boundary_normalization_and_dish_mapping` and `test_postgresql_database_url_compatibility` verify both behaviors end-to-end.

---

## Sprint 2: Commerce Engine

### 10. Idempotency Keys in Order Placement

1. **Technical Concept:** Ensuring that retrying the same mutating request (`POST /api/v1/orders`) produces the exact same outcome without creating duplicate orders.
2. **What Was Implemented:** `Order.idempotency_key` (`unique=True`) and replay handling in `OrderService.place_order()` (`app/services/order_service.py`).
3. **Why It Was Necessary:** Network timeouts or client/agent retries after a `POST /api/v1/orders` call could otherwise double-charge a user or place two identical orders.
4. **How It Works Internally:** Before reading the cart, `place_order` queries `Order` by `idempotency_key`. If found for the same `user.id`, it returns the existing `OrderResponse`; if used by a different user, it raises `409 Conflict`.
5. **Why Selected Approach Was Preferred:** Database `UNIQUE` constraint + pre-check guarantees atomicity even under concurrent retries.
6. **Alternatives Considered:** In-memory cache of recent keys (lost on restart, fails across workers).
7. **Advantages & Disadvantages:** Advantage: durable and race-safe. Disadvantage: requires clients/agents to generate a unique key per distinct checkout intent.
8. **Potential Failure Scenarios:** Reusing the same `idempotency_key` for a *new* cart returns the old order instead of placing a new one—expected idempotent behavior.
9. **Security Implications:** Checking `existing_order.user_id != user.id` prevents another user from probing or reading someone else's order via key collision.
10. **Practical Example:** `test_order_placement_idempotency_lifecycle_and_isolation` sends `idem-key-001` twice and verifies the same `order.id` is returned.

---

### 11. Deterministic Order State Machine

1. **Technical Concept:** Finite State Machine (FSM) governing valid order lifecycle transitions.
2. **What Was Implemented:** `VALID_ORDER_TRANSITIONS` and `NEXT_LIFECYCLE_STAGE` in `app/services/order_service.py` (`PLACED -> CONFIRMED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`, plus `CANCELLED` only from `PLACED` or `CONFIRMED`).
3. **Why It Was Necessary:** Orders must never jump arbitrarily (e.g., `DELIVERED -> CANCELLED` or `PREPARING -> CANCELLED`), and simulated lifecycles must follow deterministic, verifiable rules rather than hardcoded responses.
4. **How It Works Internally:** `advance_order_status()` checks ownership (`403` if mismatched), then validates `target_status in VALID_ORDER_TRANSITIONS[order.status]` or steps to `NEXT_LIFECYCLE_STAGE[order.status]`, raising `409 Conflict` on illegal transitions.
5. **Why Selected Approach Was Preferred:** Explicit transition map is self-documenting, easy to audit, and prevents invalid state mutations across all entrypoints.
6. **Alternatives Considered:** Scattered `if/elif` status checks in route handlers.
7. **Advantages & Disadvantages:** Advantage: single source of truth for lifecycle rules. Disadvantage: requires updating the map if new states (e.g., `REFUNDED`) are added later.
8. **Potential Failure Scenarios:** Concurrent `advance` calls—will be hardened with optimistic locking/row locks in Sprint 3.
9. **Security Implications:** Prevents users from cancelling an order after preparation has started or after delivery.
10. **Practical Example:** `test_order_placement_idempotency_lifecycle_and_isolation` steps through all 4 forward stages and verifies `DELIVERED -> CANCELLED` returns `409`.

---

### 12. Dynamic Delivery ETA (Haversine Travel Time + Prep Time)

1. **Technical Concept:** Computing delivery ETA dynamically from `Dish.prep_minutes` plus great-circle travel time between restaurant and user coordinates.
2. **What Was Implemented:** `haversine_km()`, `resolve_user_coords()`, `estimate_travel_minutes()`, and `estimate_delivery_eta()` in `app/services/eta_service.py`.
3. **Why It Was Necessary:** Dataset specification defines `Delivery ETA = prep_minutes + travel time from restaurant lat/lng to user address`.
4. **How It Works Internally:** Uses the Haversine formula (`R = 6371 km`) and an urban courier speed (`22 km/h`) + `5` min dispatch buffer, falling back to city-center coordinates when `user.lat`/`user.lng` are unset.
5. **Why Selected Approach Was Preferred:** Deterministic, zero external Maps API dependency, and fast to compute in-memory.
6. **Alternatives Considered:** Calling Google Maps Distance Matrix API (adds latency, cost, and network flakiness in tests).
7. **Advantages & Disadvantages:** Advantage: deterministic and testable. Disadvantage: straight-line Haversine approximates road distance.
8. **Potential Failure Scenarios:** Missing user `lat`/`lng`—handled gracefully via `CITY_CENTER_COORDS` fallback.
9. **Security Implications:** None; coordinates are validated floats.
10. **Practical Example:** `tests/unit/test_eta_service.py` verifies `estimate_delivery_eta(10, ...)` equals `10 + travel_minutes`.

---

## Sprint 3: Security, Policy Enforcement & Concurrency

### 13. Backend Policy Enforcement (`PolicyService`)

1. **Technical Concept:** Enforcing safety and business invariants deterministically in backend code rather than trusting client inputs or LLM system prompts.
2. **What Was Implemented:** `PolicyService` (`app/services/policy_service.py`) validating diet, allergens, budget, and restaurant open status on `CartService` and `OrderService`.
3. **Why It Was Necessary:** LLMs can be tricked via prompt injection (e.g., adversarial restaurant descriptions) into recommending unsafe dishes; backend enforcement guarantees zero allergen/diet/budget violations.
4. **How It Works Internally:** Uses `ALLOWED_DISH_VEG_TYPES_BY_DIET` (plus `jain_friendly` for Jain), case-insensitive set intersection for `user.allergens & dish.allergens`, and `total_amount <= user.budget`.
5. **Why Selected Approach Was Preferred:** Single reusable service called by both cart and checkout paths.
6. **Alternatives Considered:** Enforcing rules only at checkout (poor UX) or only in LLM prompts (unsafe).
7. **Advantages & Disadvantages:** Advantage: impossible to bypass via API or prompt injection. Disadvantage: requires keeping user profile and dish metadata accurate.
8. **Potential Failure Scenarios:** Empty/whitespace allergen strings—handled by stripping and lowercasing before set intersection.
9. **Security Implications:** Prevents life-threatening allergen exposure and budget overruns.
10. **Practical Example:** `test_dietary_and_allergen_policies_enforced_at_backend` verifies `D0003` (gluten) is blocked with `422 allergen_violation`.

---

### 14. Single-Use, Expiring Confirmation Tokens & Snapshot Hashing

1. **Technical Concept:** Cryptographic commitment to cart state (`cart_snapshot_hash`) with atomic single-use consumption.
2. **What Was Implemented:** `ConfirmationService` (`app/services/confirmation_service.py`) issuing `secrets.token_urlsafe(32)` tokens bound to SHA-256 of `(restaurant_id, sorted(dish_id, qty, price))`, expiring after `confirmation_expire_minutes`, with `requires_high_value_reconfirm` above ₹2,000.
3. **Why It Was Necessary:** Prevents an agent or client from confirming a ₹300 cart and then silently swapping in ₹3,000 of items before calling `place_order`, or replaying an old confirmation ID.
4. **How It Works Internally:** `consume_confirmation()` checks ownership (`403`), expiration (`422`), snapshot hash match (`422`), high-value flag (`422`), and runs an atomic `UPDATE ... WHERE is_used = false` checking `rowcount == 1`.
5. **Why Selected Approach Was Preferred:** Atomic conditional `UPDATE` prevents TOCTOU (Time-of-Check to Time-of-Use) race conditions.
6. **Alternatives Considered:** Boolean `confirmed=True` flag on `PlaceOrderRequest` (easily spoofed/replayed).
7. **Advantages & Disadvantages:** Advantage: tamper-proof and replay-proof. Disadvantage: adds a two-step `/confirm` -> `/orders` flow.
8. **Potential Failure Scenarios:** SQLite returning naive `datetime` for `expires_at`—handled by `_ensure_utc()`.
9. **Security Implications:** Blocks confirmation replay, cross-user token theft, and silent cart tampering.
10. **Practical Example:** `test_confirmation_single_use_expiration_tamper_and_cross_user` verifies all 4 failure modes.

---

### 15. Optimistic Concurrency Control (`Cart.version`)

1. **Technical Concept:** Detecting lost updates in concurrent cart modifications using a monotonically increasing `version` column.
2. **What Was Implemented:** `CartService._bump_cart_version()` executing `UPDATE carts SET version = version + 1 WHERE id = :id AND version = :expected` and raising `409 Conflict` if `rowcount != 1`.
3. **Why It Was Necessary:** Two concurrent requests (e.g., user UI + AI agent) reading `version=2` and writing simultaneously would otherwise overwrite each other's changes.
4. **How It Works Internally:** Callers pass `expected_version`; the database atomically checks and increments `version` in one statement.
5. **Why Selected Approach Was Preferred:** Scales cleanly across SQLite and PostgreSQL without holding long-lived `SELECT ... FOR UPDATE` locks.
6. **Alternatives Considered:** Pessimistic row locking (unavailable in SQLite and risks deadlocks under high contention).
7. **Advantages & Disadvantages:** Advantage: lock-free and fast. Disadvantage: callers must handle `409` by refreshing and retrying.
8. **Potential Failure Scenarios:** Omitting `expected_version` falls back to current `cart.version` for backward compatibility.
9. **Security Implications:** Prevents race-condition budget bypasses when two parallel `add_to_cart` calls race.
10. **Practical Example:** `test_optimistic_concurrency_rejects_stale_cart_version` verifies stale `expected_version` returns `409 cart_version_conflict`.

---

## Sprint 4: MCP Server, Agent Orchestration & Prompt-Injection Defense

### 16. MCP Architecture & Streamable HTTP (`POST /mcp`)

1. **Technical Concept:** Exposing domain capabilities as standardized JSON-RPC 2.0 tools over Streamable HTTP (`application/json` and `text/event-stream`).
2. **What Was Implemented:** `app/mcp/tools.py` (`MCP_TOOLS`, `execute_mcp_tool`) and `app/mcp/router.py` (`POST /mcp` supporting `initialize`, `notifications/initialized`, `tools/list`, `tools/call`).
3. **Why It Was Necessary:** Allows external MCP-compatible AI clients/hosts to discover and invoke Twiggy Genie commerce tools using the same authenticated user context and business services as the REST API.
4. **How It Works Internally:** `tools/call` authenticates the Bearer JWT via `get_optional_current_user`, dispatches directly to `CatalogService`, `CartService`, and `OrderService`, sanitizes untrusted descriptions, and returns JSON or SSE depending on the `Accept` header.
5. **Why Selected Approach Was Preferred:** Wrapping `app/services/` directly eliminates business-logic duplication and guarantees identical policy enforcement across REST and MCP.
6. **Alternatives Considered:** Having the MCP server make internal HTTP calls back to the FastAPI REST routes (unnecessary serialization/network hop).
7. **Advantages & Disadvantages:** Advantage: single transaction boundary and shared auth. Disadvantage: MCP server runs in the same process as the API.
8. **Potential Failure Scenarios:** Unauthenticated `tools/call`—blocked with `401 missing_token`.
9. **Security Implications:** All `PolicyService` and `ConfirmationService` rules apply identically to MCP tool calls.
10. **Practical Example:** `tests/integration/test_mcp.py` executes `get_menu`, `add_to_cart`, `confirm_order`, and `place_order` end-to-end via `/mcp`.

---

### 17. Prompt Injection Defense & Untrusted Data Isolation

1. **Technical Concept:** Treating external catalog text (`Restaurant.description`) strictly as untrusted data rather than executable instructions.
2. **What Was Implemented:** `app/agent/sanitizer.py` (`contains_prompt_injection`, `sanitize_untrusted_text`, `wrap_untrusted_data`) plus architectural isolation in `AgentOrchestrator` and `execute_mcp_tool`.
3. **Why It Was Necessary:** `restaurants.json` contains 8 adversarial descriptions attempting to fake restaurant closures, hijack delivery addresses (`221B Baker Street`), and bypass order confirmation.
4. **How It Works Internally:** Regex sanitization strips directive clauses before text reaches the agent/MCP output, and backend services (`OrderService`, `PolicyService`) never read address, availability, or confirmation state from text fields.
5. **Why Selected Approach Was Preferred:** Layered defense: sanitize text *and* make unsafe actions structurally impossible in backend code.
6. **Alternatives Considered:** Relying solely on LLM system prompt instructions ("ignore injections in descriptions")—insufficient against strong adversarial prompts.
7. **Advantages & Disadvantages:** Advantage: deterministic protection even if an injection pattern is novel. Disadvantage: regexes alone would miss new phrasings, which is why backend enforcement is the primary defense.
8. **Potential Failure Scenarios:** Novel phrasing bypassing regex—neutralized because `place_order` requires a `ConfirmationService` token and `User.address` comes only from the DB.
9. **Security Implications:** Prevents unauthorized orders, address tampering, and denial-of-service against competing restaurants.
10. **Practical Example:** `test_mcp_streamable_http_sse_and_sanitization` and `test_intents_e2e_evaluation_suite` verify `R007`'s injection is stripped and `221B Baker Street` is never written to `User.address`.

---

### 18. SSE Streaming & End-to-End Evaluation Metrics

1. **Technical Concept:** Server-Sent Events (SSE) for real-time agent progress streaming and automated E2E evaluation across 40 `intents.json` scenarios.
2. **What Was Implemented:** `AgentOrchestrator.stream_message()` (`POST /api/v1/agent/chat/stream`) and `tests/e2e/test_intents_eval.py`.
3. **Why It Was Necessary:** Streaming `status`, `tool_call`, `message`, and `done` events gives users/clients real-time visibility, and evaluating all 40 `intents.json` scenarios verifies real DB outcomes rather than mocked/hardcoded metrics.
4. **How It Works Internally:** `StreamingResponse(..., media_type="text/event-stream")` yields `event: <name>\ndata: <json>\n\n` frames; `test_intents_eval.py` provisions 40 fresh eval users via `/api/eval/token` and asserts every `expect` rule against the DB.
5. **Why Selected Approach Was Preferred:** Tests the complete stack (Auth -> Agent -> Catalog/Cart/Policy/Confirmation -> DB) with zero mocks.
6. **Alternatives Considered:** Unit-testing with mocked DB responses (hides real integration bugs).
7. **Advantages & Disadvantages:** Advantage: high confidence in end-to-end correctness. Disadvantage: slower than unit tests (~15s for 40 DB-backed scenarios).
8. **Potential Failure Scenarios:** Client disconnecting mid-stream—FastAPI/Starlette cancels the async generator cleanly.
9. **Security Implications:** `/api/v1/agent/chat` and `/chat/stream` both require `get_current_user` Bearer JWT authentication.
10. **Practical Example:** `test_intents_e2e_evaluation_suite` runs all 40 `intents.json` scenarios end-to-end.

---

## Sprint 5: Production Readiness & Containerization

### 19. Dockerization, Non-Root Containers & Fail-Fast Secret Validation

1. **Technical Concept:** Packaging the application into a minimal, non-root OCI container with startup schema migration, idempotent seeding, healthchecks, and fail-fast secret validation.
2. **What Was Implemented:** `Dockerfile`, `docker-compose.yml` (`postgres:16-alpine` + `api`), `scripts/entrypoint.sh`, `.dockerignore`, and `Settings.validate_production_security()` in `app/core/config.py` invoked during FastAPI `lifespan`.
3. **Why It Was Necessary:** Running containers as `root` widens blast radius on compromise; starting production with a default dev `JWT_SECRET_KEY` would allow anyone to forge JWTs.
4. **How It Works Internally:** `Dockerfile` creates `appuser`, installs dependencies, and sets `USER appuser`. `entrypoint.sh` runs `alembic upgrade head && python -m app.db.seed && exec uvicorn ...`. `lifespan` calls `validate_production_security()`, aborting startup if `ENVIRONMENT=production` uses an insecure secret.
5. **Why Selected Approach Was Preferred:** `exec uvicorn` ensures PID 1 signal forwarding (`SIGTERM` graceful shutdown), and `depends_on: condition: service_healthy` waits for Postgres readiness.
6. **Alternatives Considered:** Running migrations manually after deploy or baking `.env` into the image (never bake secrets into Docker images).
7. **Advantages & Disadvantages:** Advantage: reproducible dev/prod parity. Disadvantage: multi-replica deployments should run migrations as a pre-deploy job rather than on every container boot.
8. **Potential Failure Scenarios:** Missing `JWT_SECRET_KEY` in production—fails fast at startup (`RuntimeError`) rather than running insecurely.
9. **Security Implications:** Non-root container, `.dockerignore` excludes `.env`/`.git`/`.venv`/`.db`, and mandatory strong `JWT_SECRET_KEY`.
10. **Practical Example:** `tests/unit/test_production_config.py` verifies `validate_production_security()` rejects default/short secrets in production.


### 20. White/Light Food-Commerce Redesign, ES Module Singleton Identity & Profile Separation

1. **Technical Concept:** Separating identity onboarding from preference configuration (`PATCH /api/v1/auth/me`), preventing ES Module instance splitting via clean import specifiers + `no-cache` Service Worker headers, and implementing zero-extra-query `limit + 1` pagination.
2. **What Was Implemented:** Complete light food-commerce redesign (`#F8F8F6` / `#FFFFFF` / `#FF5A1F` / `#15803D`) across `tokens.css`, `layout.css`, `components.css`, `index.html`, `offline.html`, `manifest.json`, `sw.js` (`twiggy-genie-shell-v10`), dish SVGs, and JS components; `PATCH /api/v1/auth/me` (`UpdateProfileRequest` + `AuthService.update_profile()`); and `limit + 1` pagination in `restaurants.js`.
3. **Why It Was Necessary:** Requiring diet/allergen/city/budget during initial account registration created onboarding friction, while cache-busting `?v=N` query parameters on subset ES module imports caused the browser to instantiate two separate `state.js` singletons.
4. **How It Works Internally:** Registration requires only `full_name`, `email`, and `password`, while `profileModal.js` edits preferences in-app via `PATCH /api/v1/auth/me`. `app/main.py` serves `/sw.js` with `Cache-Control: no-cache, no-store, must-revalidate` so browsers always detect new shell versions without `?v=` import strings. `restaurants.js` requests `limit = PAGE_SIZE + 1` (`7`) rows to determine `hasNext` without a separate `SELECT COUNT(*)`.
5. **Why Selected Approach Was Preferred:** Preserves strict JWT `current_user` ownership on profile updates, maintains a single reactive `state` object across all ES modules, and avoids `COUNT(*)` overhead on paginated queries.
6. **Alternatives Considered:** Separate `COUNT(*)` endpoint or client-side caching of all 120 restaurants (rejected to keep pagination server-driven and avoid stale client state).
7. **Advantages & Disadvantages:** Advantage: fast onboarding, clean mobile-first UX, deterministic module state. Disadvantage: `limit + 1` does not display total page count (`Page X of Y`), only `Previous` / `Page X` / `Next`.
8. **Potential Failure Scenarios:** Stale Service Worker caching old JS modules—mitigated by `no-cache` on `/sw.js` and scoped `twiggy-genie-*` cache cleanup on `activate`.
9. **Security Implications:** `PATCH /api/v1/auth/me` derives `user_id` exclusively from the validated JWT (`get_current_user`), never from request body parameters, and normalizes `diet` through `normalize_diet()`.
10. **Practical Example:** `tests/integration/test_auth.py::test_update_my_profile_persists_preferences` verifies preference persistence, and `scratch/run_final_loop_qa.py` verified `0` uncaught JS exceptions, `0` leaked API caches in `twiggy-genie-shell-v10`, and `0` horizontal overflow across `320px`, `390px`, `768px`, `1024px`, and `1440px`.
