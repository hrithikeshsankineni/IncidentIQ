"""FastAPI application entry point."""

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from incidentiq.api.routers import hypotheses, incidents, investigations
from incidentiq.core.config import get_settings
from incidentiq.core.exceptions import IncidentIQError, NotFoundError, ValidationError
from incidentiq.core.logging import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging()
    settings = get_settings()
    logger.info("application_starting", env=settings.app_env, version="0.1.0")
    yield
    logger.info("application_shutdown")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="IncidentIQ",
        description="Production-grade incident investigation agent",
        version="0.1.0",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if not settings.is_production else [],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Domain exception handlers
    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": exc.message, **exc.details})

    @app.exception_handler(ValidationError)
    async def validation_handler(request: Request, exc: ValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": exc.message, **exc.details})

    @app.exception_handler(IncidentIQError)
    async def domain_error_handler(request: Request, exc: IncidentIQError) -> JSONResponse:
        logger.error("domain_error", error=str(exc), details=exc.details)
        return JSONResponse(status_code=500, content={"detail": exc.message})

    # Routers
    app.include_router(incidents.router, prefix="/api/v1")
    app.include_router(investigations.router, prefix="/api/v1")
    app.include_router(hypotheses.router, prefix="/api/v1")

    @app.get("/health", tags=["ops"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": "0.1.0"}

    return app


app = create_app()


def run() -> None:
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "incidentiq.api.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=not settings.is_production,
    )
