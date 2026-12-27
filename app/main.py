"""FastAPI application entrypoint for Twiggy Genie."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.agent import agent_router
from app.api.auth import auth_router, eval_router
from app.api.cart import cart_router
from app.api.catalog import catalog_router
from app.api.orders import orders_router
from app.mcp.router import mcp_router
from app.core.config import get_settings
from app.core.exceptions import TwiggyGenieError
from app.core.logging import configure_logging, get_logger
from app.db.session import get_db

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    settings.validate_production_security()
    logger.info("app_starting", app_name=settings.app_name, environment=settings.environment)
    yield
    logger.info("app_shutting_down", app_name=settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    @application.exception_handler(TwiggyGenieError)
    async def domain_exception_handler(
        request: Request, exc: TwiggyGenieError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    application.include_router(auth_router)
    application.include_router(eval_router)
    application.include_router(catalog_router)
    application.include_router(cart_router)
    application.include_router(orders_router)
    application.include_router(agent_router)
    application.include_router(mcp_router)

    @application.middleware("http")
    async def static_no_cache_middleware(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/static/") or request.url.path == "/":
            response.headers.setdefault("Cache-Control", "no-cache, must-revalidate")
        return response

    static_dir = Path(__file__).resolve().parent / "static"
    if static_dir.exists():
        application.mount("/static", StaticFiles(directory=static_dir), name="static")

        @application.get("/", include_in_schema=False)
        async def serve_pwa_index() -> FileResponse:
            return FileResponse(static_dir / "index.html", media_type="text/html")

        @application.get("/manifest.json", include_in_schema=False)
        async def serve_manifest() -> FileResponse:
            return FileResponse(
                static_dir / "manifest.json",
                media_type="application/manifest+json",
            )

        @application.get("/sw.js", include_in_schema=False)
        async def serve_service_worker() -> FileResponse:
            return FileResponse(
                static_dir / "sw.js",
                media_type="application/javascript",
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )

        @application.get("/offline.html", include_in_schema=False)
        async def serve_offline() -> FileResponse:
            return FileResponse(static_dir / "offline.html", media_type="text/html")

    @application.get("/health", tags=["system"])
    async def health_check(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
        """Verify service and database connectivity dynamically."""
        await db.execute(text("SELECT 1"))
        return {
            "status": "healthy",
            "database": "connected",
            "version": settings.app_version,
            "environment": get_settings().environment,
        }

    return application


app = create_app()

