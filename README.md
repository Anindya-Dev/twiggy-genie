# Twiggy Genie

Production-oriented AI commerce platform for food discovery, dietary/allergen-safe ordering, MCP tool execution, and agent orchestration.

## Architecture

Twiggy Genie is built as a **Modular Monolith** using FastAPI, SQLAlchemy 2.0 (async), Alembic, and Pydantic v2. All interfaces (REST API, MCP Streamable HTTP Server, AI Agent) share a single business service layer (`app/services/`) to prevent logic duplication and enforce security/policy rules at the backend boundary.

## Quickstart (Local Development)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

## Quickstart (Docker Compose — PostgreSQL + API)

```powershell
$env:JWT_SECRET_KEY = "replace-with-a-strong-32-byte-secret"
docker compose up --build
```

The container entrypoint runs `alembic upgrade head`, seeds `twiggy_genie_v1` idempotently, and starts `uvicorn` as non-root user `appuser`.

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

### Evaluation Results (`twiggy_genie_v1/intents.json` — 40 Scenarios)
Executed via `tests/e2e/test_intents_eval.py::test_intents_e2e_evaluation_suite`:
- **Total Scenarios:** `40 / 40`
- **Task Success Rate:** `1.0` (`100%`)
- **Constraint Violation Rate:** `0.0` (`0%`)
- **Avg Tool Calls / Task:** `4.4`
- **Avg Latency:** `20.48 ms` (deterministic planner; `GROQ_API_KEY` optional for hybrid LLM mode)

## Getting a Test / MCP Bearer Token

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```
Returns `201 Created` with `{"token": "<jwt>", "access_token": "<jwt>", "token_type": "bearer", "user": {...}}`. Use `Authorization: Bearer <token>` for `/mcp` and `/api/v1/*`.

## Frontend PWA Architecture

- **Tech Stack:** Vanilla HTML5, CSS3 (White/Light Food-Commerce design tokens: `#F8F8F6` canvas, `#FFFFFF` cards, `#FF5A1F` coral-orange, `#15803D` green, with `clamp()` fluid typography), and ES Modules served directly by FastAPI (`GET /` -> `app/static/index.html`, `/static/*`, `/manifest.json`, `/sw.js`, `/offline.html`). Zero Node.js build pipeline.
- **PWA Installation:** Includes `192×192`, `512×512`, and `maskable` PNG icons in `app/static/icons/`. Installable via Chrome/Edge/iOS/Android "Add to Home Screen" / "Install App".
- **Service Worker Security:** `sw.js` (`twiggy-genie-shell-v10`, served with `Cache-Control: no-cache, no-store, must-revalidate`) caches only static shell assets using network-first strategy and **strictly excludes** `/api/*`, `/mcp`, non-`GET` requests, and `Authorization`-bearing requests.
- **Authentication & Profile Flow:** Supports lightweight 3-field Registration (`POST /api/v1/auth/register`), Sign In (`POST /api/v1/auth/login`), Quick Eval Mode (`POST /api/eval/token`), and in-app dietary/allergen/city/budget editing (`PATCH /api/v1/auth/me`), storing the JWT strictly in `sessionStorage` (`twiggy_access_token`). Any `401` clears the session automatically.
- **Catalog & Pagination:** Real dataset cuisine pills (`Biryani`, `Chinese`, `Desserts`, `Healthy`, `North Indian`, `Seafood`, `South Indian`, `Street Food`) and diet filters (`veg`, `jain`, `eggetarian`, `nonveg`) backed by `limit + 1` / `offset` pagination (6 restaurants per page).
- **AI SSE Streaming:** `app/static/js/api/agent.js` consumes `POST /api/v1/agent/chat/stream` via `fetch()` + `ReadableStream`, parsing partial chunks and rendering `status`, `tool_call`, `message`, and `done` events safely with `textContent` (no `innerHTML`).
- **Known Limitations:**
  - `twiggy_genie_v1` does not include external `image_url` fields, so dishes use local dish-matched SVG illustrations (`app/static/images/`).
  - Agent requests are single-turn per SSE call (`POST /api/v1/agent/chat/stream`).
  - Live Docker Compose + PostgreSQL runtime verification remains pending because the Docker Desktop Linux engine was unavailable on the local Windows host.

## Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [Architecture Decision Records](docs/ARCHITECTURE_DECISIONS.md)
- [API Specification](docs/API_SPEC.md)
- [MCP Setup Guide](docs/MCP_SETUP.md)
- [Security Architecture](docs/SECURITY.md)
- [Engineering Learning Log](docs/ENGINEERING_LEARNING_LOG.md)
