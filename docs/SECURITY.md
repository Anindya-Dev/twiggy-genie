# Security Architecture

## Core Security Principles

1. **No LLM-Only Policy Enforcement:** Dietary (`veg`, `jain`, `eggetarian`, `nonveg`), allergen, budget (`user.budget` = maximum total order amount in ₹, enforced on both cart mutations and checkout), and closed-restaurant rules are enforced deterministically in `PolicyService` (`app/services/policy_service.py`).
2. **Authentication & Per-User Isolation:** First-party JWT (`HS256`, `PyJWT`) with `bcrypt` salted password hashing, `exp`/`iat`/`sub` validation, and strict ownership checks (`403 Forbidden`) on profiles, carts, confirmations, and orders.
3. **Confirmation Integrity:** Checkout requires a single-use, expiring `OrderConfirmation` ID (`secrets.token_urlsafe(32)`) bound to a SHA-256 `cart_snapshot_hash`. Orders above `HIGH_VALUE_ORDER_THRESHOLD` (₹2,000) require `high_value_confirmed=True`.
4. **Concurrency & Race Condition Protection:**
   - Atomic `UPDATE order_confirmations SET is_used = true WHERE id = :id AND is_used = false` prevents double-spend of confirmation tokens.
   - Optimistic concurrency (`Cart.version`) prevents lost updates on concurrent cart modifications.
   - Unique `Order.idempotency_key` prevents duplicate orders on network retries.
5. **Untrusted Data Isolation:** Restaurant descriptions in `twiggy_genie_v1/restaurants.json` contain adversarial prompt injections; Sprint 4 will wrap untrusted catalog text with prompt-injection defenses.
6. **Database-Level Integrity:** `CHECK`, `UNIQUE`, and `FOREIGN KEY` constraints plus parameterized SQLAlchemy queries protect against SQL injection and invalid state.
