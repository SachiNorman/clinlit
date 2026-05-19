"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.auth.csrf import CSRFMiddleware
from app.auth.router import router as auth_router
from app.core.db import init_db, shutdown_db
from app.core.logging import configure_logging
from app.core.redis import init_redis, shutdown_redis
from app.core.request_id import RequestIDMiddleware
from app.core.settings import get_settings


def create_app(init_infra: bool = True) -> FastAPI:
    settings = get_settings()
    configure_logging(level=settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if init_infra:
            init_db()
            init_redis()
        try:
            yield
        finally:
            if init_infra:
                await shutdown_db()
                await shutdown_redis()

    app = FastAPI(title="ClinLit", version="0.1.0", lifespan=lifespan)
    # Middleware applies in reverse order of registration; RequestID wraps CSRF.
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(CSRFMiddleware)
    app.include_router(health_router)
    app.include_router(auth_router)
    return app
