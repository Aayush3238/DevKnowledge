"""FastAPI application assembly. Routes contain no business logic."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from arq.connections import create_pool
from fastapi import FastAPI

from devknowledge import __version__
from devknowledge.agent.routes import router as agent_router
from devknowledge.architecture.routes import router as architecture_router
from devknowledge.auth.routes import router as auth_router
from devknowledge.chat.routes import router as chat_router
from devknowledge.config import Settings, get_settings
from devknowledge.db.session import build_engine, build_redis, build_sessionmaker
from devknowledge.github.routes import router as github_router
from devknowledge.github.routes_webhook import router as webhook_router
from devknowledge.repositories.job_routes import router as indexing_router
from devknowledge.repositories.routes import router as repositories_router
from devknowledge.retrieval.routes import router as search_router
from devknowledge.security.csrf import install_csrf_middleware
from devknowledge.shared.errors import install_error_handlers
from devknowledge.shared.logging import configure_logging, get_logger
from devknowledge.shared.middleware import install_request_middleware
from devknowledge.shared.routes import router as health_router
from devknowledge.worker.settings import build_redis_settings
from devknowledge.workspaces.routes import router as workspaces_router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    configure_logging(settings)

    engine = build_engine(settings)
    app.state.engine = engine
    app.state.sessionmaker = build_sessionmaker(engine)
    app.state.redis = build_redis(settings)
    # Tests inject a fake queue via app.state.arq_redis; no live Redis in test runs.
    if settings.environment != "test":
        app.state.arq_redis = await create_pool(build_redis_settings(settings))

    logger.info("Application started", extra={"environment": settings.environment})
    try:
        yield
    finally:
        if getattr(app.state, "arq_redis", None) is not None:
            await app.state.arq_redis.close()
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
    resolved_settings = settings or get_settings()
    app.state.settings = resolved_settings
    install_error_handlers(app)
    install_request_middleware(app)
    install_csrf_middleware(app)
    app.include_router(health_router)
    app.include_router(auth_router, prefix=resolved_settings.api_v1_prefix)
    app.include_router(workspaces_router, prefix=resolved_settings.api_v1_prefix)
    app.include_router(github_router, prefix=resolved_settings.api_v1_prefix)
    app.include_router(repositories_router, prefix=resolved_settings.api_v1_prefix)
    app.include_router(indexing_router, prefix=resolved_settings.api_v1_prefix)
    app.include_router(chat_router, prefix=resolved_settings.api_v1_prefix)
    app.include_router(architecture_router, prefix=resolved_settings.api_v1_prefix)
    app.include_router(webhook_router)
    app.include_router(agent_router, prefix=resolved_settings.api_v1_prefix)
    app.include_router(search_router, prefix=resolved_settings.api_v1_prefix)
    return app


app = create_app()
