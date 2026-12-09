"""FastAPI application assembly. Routes contain no business logic."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from devknowledge import __version__
from devknowledge.config import Settings, get_settings
from devknowledge.db.session import build_engine, build_redis, build_sessionmaker
from devknowledge.shared.errors import install_error_handlers
from devknowledge.shared.logging import configure_logging, get_logger
from devknowledge.shared.middleware import install_request_middleware
from devknowledge.shared.routes import router as health_router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    configure_logging(settings)

    engine = build_engine(settings)
    app.state.engine = engine
    app.state.sessionmaker = build_sessionmaker(engine)
    app.state.redis = build_redis(settings)

    logger.info("Application started", extra={"environment": settings.environment})
    try:
        yield
    finally:
        await app.state.redis.aclose()
        await engine.dispose()
        logger.info("Application stopped")


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(
        title="DevKnowledge API",
        version=__version__,
        description="Repository-aware code intelligence API",
        lifespan=lifespan,
    )
    app.state.settings = settings or get_settings()
    install_error_handlers(app)
    install_request_middleware(app)
    app.include_router(health_router)
    return app


app = create_app()
