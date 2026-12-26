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

## Frontend PWA Architecture

- **Tech Stack:** Vanilla HTML5, CSS3 (Dark Neo-Brutalist tokens with `clamp()` fluid typography), and ES Modules served directly by FastAPI (`GET /` -> `app/static/index.html`, `/static/*`, `/manifest.json`, `/sw.js`, `/offline.html`). Zero Node.js build pipeline.
- **PWA Installation:** Includes `192×192`, `512×512`, and `maskable` PNG icons in `app/static/icons/`. Installable via Chrome/Edge/iOS/Android "Add to Home Screen" / "Install App".
- **Service Worker Security:** `sw.js` (`twiggy-genie-shell-v3`) caches only static shell assets using network-first strategy and **strictly excludes** `/api/*`, `/mcp`, non-`GET` requests, and `Authorization`-bearing requests.
- **Authentication Flow:** Evaluation onboarding uses `POST /api/eval/token` (or `/api/v1/auth/login`), storing the JWT strictly in `sessionStorage` (`twiggy_access_token`). Any `401` clears the session automatically.
- **AI SSE Streaming:** `app/static/js/api/agent.js` consumes `POST /api/v1/agent/chat/stream` via `fetch()` + `ReadableStream`, parsing partial chunks and rendering `status`, `tool_call`, `message`, and `done` events safely with `textContent` (no `innerHTML`).
- **Known Limitations:**
  - `twiggy_genie_v1` does not include external `image_url` fields, so dishes use local dish-matched SVG illustrations (`app/static/images/`).
  - Meal-time and high-protein categories map to existing backend filters without fabricating dish metadata.
  - Agent requests are single-turn per SSE call (`POST /api/v1/agent/chat/stream`).

## Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [Architecture Decision Records](docs/ARCHITECTURE_DECISIONS.md)
- [API Specification](docs/API_SPEC.md)
- [MCP Setup Guide](docs/MCP_SETUP.md)
- [Security Architecture](docs/SECURITY.md)
- [Engineering Learning Log](docs/ENGINEERING_LEARNING_LOG.md)
