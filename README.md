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

## Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [Architecture Decision Records](docs/ARCHITECTURE_DECISIONS.md)
- [API Specification](docs/API_SPEC.md)
- [MCP Setup Guide](docs/MCP_SETUP.md)
- [Security Architecture](docs/SECURITY.md)
- [Engineering Learning Log](docs/ENGINEERING_LEARNING_LOG.md)
