# Twiggy Genie

Production-oriented AI commerce platform for food discovery, dietary/allergen-safe ordering, and MCP-powered agent orchestration.

## Architecture

Twiggy Genie is built as a **Modular Monolith** using FastAPI, SQLAlchemy 2.0 (async), Alembic, and Pydantic v2. All interfaces (REST API, MCP Server, AI Agent) share a single business service layer (`app/services/`) to prevent logic duplication and enforce security/policy rules at the backend boundary.

## Quickstart (Local Development)

1. **Create and activate virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure environment:**
   ```powershell
   Copy-Item .env.example .env
   ```

3. **Run database migrations:**
   ```powershell
   .\.venv\Scripts\alembic.exe upgrade head
   ```

4. **Seed catalog data (`R001`–`R120`, `D0001`–`D3000`):**
   ```powershell
   .\.venv\Scripts\python.exe -m app.db.seed
   ```

5. **Run the API server:**
   ```powershell
   .\.venv\Scripts\uvicorn.exe app.main:app --reload
   ```

6. **Run tests:**
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   ```

## Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [Architecture Decision Records](docs/ARCHITECTURE_DECISIONS.md)
- [Engineering Learning Log](docs/ENGINEERING_LEARNING_LOG.md)
- [Security Architecture](docs/SECURITY.md)

