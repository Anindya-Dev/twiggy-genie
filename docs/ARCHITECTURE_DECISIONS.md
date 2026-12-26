# Architecture Decision Records

## ADR-001: Modular Monolith vs Microservices

- **Decision ID:** ADR-001
- **Context:** Twiggy Genie requires a REST API, an MCP server, an AI agent, authentication, and transactional commerce (cart, policy validation, order placement).
- **Problem:** Should we split the platform into separate microservices (Catalog, Cart, Order, Auth, Agent) or build a Modular Monolith?
- **Options Considered:**
  1. **Microservices:** Separate services with HTTP/gRPC boundaries and independent databases.
  2. **Modular Monolith:** Single deployable FastAPI codebase with strict internal module boundaries (`core`, `db`, `models`, `schemas`, `services`, `api`, `mcp`, `agent`).
- **Selected Approach:** Modular Monolith.
- **Reason for Selection:**
  - Cart updates, dietary/allergen checks, confirmation consumption, and order creation must execute in a single ACID database transaction.
  - The REST API, MCP server, and AI agent can directly invoke the same `app/services/` layer without network serialization overhead or duplicated business rules.
  - Avoids distributed-systems complexity (saga orchestration, service discovery, distributed tracing) that is unjustified at this scale.
- **Trade-offs:**
  - All modules share the same Python runtime and deployment unit.
  - Requires discipline to keep module boundaries clean (API/MCP must never bypass `services/`).
- **Consequences:** Faster development, simpler integration testing, strong transactional consistency, and straightforward extraction of `mcp/` or `agent/` later if scaling demands it.

---

## ADR-002: SQLAlchemy 2.0 Async + Alembic Migrations

- **Decision ID:** ADR-002
- **Context:** The platform needs typed ORM models, async I/O with FastAPI, and reproducible schema evolution from SQLite (local dev/tests) to PostgreSQL (production).
- **Problem:** How should database access and schema migrations be managed?
- **Options Considered:**
  1. Raw SQL queries with manual schema scripts.
  2. SQLAlchemy 2.0 async ORM with Alembic migrations.
- **Selected Approach:** SQLAlchemy 2.0 async ORM + Alembic.
- **Reason for Selection:**
  - Parameterized queries by default prevent SQL injection.
  - Typed `Mapped[...]` columns catch schema mismatches early.
  - Alembic provides versioned, reversible (`upgrade`/`downgrade`) schema migrations.
  - `aiosqlite` locally and `asyncpg` in production share the same ORM layer.
- **Trade-offs:** Slight learning curve for async session lifecycle and SQLite-specific `PRAGMA foreign_keys=ON` handling in tests.
- **Consequences:** Clean separation between domain models and storage engine; easy migration to PostgreSQL in Sprint 5.

---

## ADR-003: First-Party JWT (`PyJWT` + `bcrypt`) vs. Third-Party Auth (Clerk)

- **Decision ID:** ADR-003
- **Context:** Twiggy Genie requires genuine user registration, login, token expiration, per-user data isolation, and deterministic offline/CI testing across REST, MCP, and the `intents.json` evaluation harness.
- **Problem:** Should authentication be delegated to a hosted third-party SaaS provider (Clerk) or implemented as first-party JWT authentication?
- **Options Considered:**
  1. **Clerk (Hosted Auth SaaS):** Managed auth with prebuilt UIs, OAuth, and JWKS-verified JWTs.
  2. **First-Party JWT (`PyJWT` + `bcrypt`):** Self-contained `/api/v1/auth/register`, `/api/v1/auth/login`, and `/api/eval/token` backed by salted `bcrypt` password hashing and HS256-signed JWTs.
- **Selected Approach:** First-Party JWT (`PyJWT` + `bcrypt`).
- **Reason for Selection:**
  - Zero external SaaS or network dependencies: integration tests, security tests, Docker containers, and `intents.json` evaluation runs execute deterministically offline without Clerk API keys or auth mocking.
  - Enables genuine end-to-end security testing (salted password hashing, expired tokens, tampered signatures, and cross-user 403 isolation) against real token validation.
  - Tightly integrates with the `users` profile table (`diet`, `allergens`, `city`, `address`, `budget`) across REST, MCP, and evaluation harnesses.
- **Trade-offs:** Does not provide out-of-the-box social OAuth or hosted UI components, which are unnecessary for an API/MCP/agent-first commerce platform.
- **Consequences:** Full ownership of authentication security, predictable test execution, and a clean path to add OAuth/JWKS later if a consumer web frontend requires it.

