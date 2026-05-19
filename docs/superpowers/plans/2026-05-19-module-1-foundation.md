# Module 1 — Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up a Docker-Composed FastAPI backend with Postgres + Redis, settings, structured logging, async DB access, Alembic migrations, user accounts (fastapi-users), CSRF protection, and an audit-event writer — the foundation every other module will sit on top of.

**Architecture:** Python 3.12 + FastAPI + SQLAlchemy 2.x async + Postgres 16 + Redis 7 + Dramatiq (broker wired but no actors yet) + fastapi-users 15.x + Alembic + structlog. All packaged with `uv`. Three services in Docker Compose: `web`, `postgres`, `redis`. The worker container lands in Module 6 (LLM layer) when there's a Dramatiq actor to run.

**Tech Stack:** Python 3.12, uv, FastAPI, SQLAlchemy 2.x (async), Alembic, asyncpg, Pydantic Settings v2, structlog, fastapi-users[sqlalchemy] v15.x, Argon2, pytest, pytest-asyncio, httpx (async test client), Docker Compose.

**Conventions throughout this plan:**
- Working directory for shell commands: project root `C:\projects\ClinLit\`.
- All Python commands prefixed with `uv run` per user preference. Never bare `python` or `pip`.
- Tests live next to code: `backend/tests/<mirrors app layout>`. One test file per source file.
- Each task ends with a commit. Commit messages use the `module1: <area>: <change>` format.

---

## File Structure (created by this plan)

```
ClinLit/
├── .gitignore                                NEW
├── docker-compose.yml                        NEW
├── docker-compose.dev.yml                    NEW
├── README.md                                 NEW
├── docs/
│   └── setup.md                              NEW
└── backend/
    ├── pyproject.toml                        NEW
    ├── .env.example                          NEW
    ├── Dockerfile                            NEW
    ├── alembic.ini                           NEW
    ├── alembic/
    │   ├── env.py                            NEW (async)
    │   ├── script.py.mako                    NEW (Alembic default)
    │   └── versions/
    │       └── 0001_baseline.py              NEW (users + audit_events)
    ├── app/
    │   ├── __init__.py                       NEW
    │   ├── main.py                           NEW (FastAPI app, middleware, lifespan)
    │   ├── core/
    │   │   ├── __init__.py                   NEW
    │   │   ├── settings.py                   NEW (Pydantic Settings v2)
    │   │   ├── logging.py                    NEW (structlog config)
    │   │   ├── request_id.py                 NEW (X-Request-ID middleware)
    │   │   ├── db.py                         NEW (async engine + get_db)
    │   │   └── redis.py                      NEW (async redis client factory)
    │   ├── auth/
    │   │   ├── __init__.py                   NEW
    │   │   ├── models.py                     NEW (User SQLAlchemy model)
    │   │   ├── schemas.py                    NEW (UserRead/Create/Update)
    │   │   ├── manager.py                    NEW (fastapi-users UserManager)
    │   │   ├── deps.py                       NEW (current_user, require_admin)
    │   │   ├── csrf.py                       NEW (synchronizer token middleware)
    │   │   └── router.py                     NEW (mounted /auth routes)
    │   ├── audit/
    │   │   ├── __init__.py                   NEW
    │   │   ├── models.py                     NEW (AuditEvent model)
    │   │   └── writer.py                     NEW (record() function)
    │   └── api/
    │       ├── __init__.py                   NEW
    │       └── health.py                     NEW (/health, /ready)
    └── tests/
        ├── __init__.py                       NEW
        ├── conftest.py                       NEW (fixtures: db, client, user)
        ├── test_settings.py                  NEW
        ├── test_logging.py                   NEW
        ├── test_db.py                        NEW
        ├── test_health.py                    NEW
        ├── test_auth.py                      NEW
        ├── test_csrf.py                      NEW
        └── test_audit.py                     NEW
```

**Responsibilities (one per file):**
- `core/settings.py` — Loads all configuration via Pydantic Settings; single resolver.
- `core/logging.py` — Configures structlog (JSON output, request-id processor).
- `core/request_id.py` — ASGI middleware that injects/propagates `X-Request-ID`.
- `core/db.py` — Async SQLAlchemy engine + sessionmaker + `get_db` FastAPI dependency.
- `core/redis.py` — Async Redis client factory (used later by rate limiters and Dramatiq).
- `auth/models.py` — User SQLAlchemy model (extends fastapi-users SQLAlchemy base).
- `auth/manager.py` — fastapi-users `UserManager` wiring Argon2 hashing and lifecycle hooks.
- `auth/csrf.py` — Synchronizer-token CSRF middleware (issues + verifies tokens).
- `auth/deps.py` — `current_user` and `require_admin` dependencies.
- `audit/models.py` — AuditEvent table model.
- `audit/writer.py` — Module-private `record(...)` helper; the only writer.
- `api/health.py` — `/health` (liveness) and `/ready` (DB + Redis ping) endpoints.
- `main.py` — App factory: registers middleware in correct order, mounts routers, lifespan.

---

## Task 1: Project scaffold + dependency manifest

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/.env.example`
- Create: `backend/app/__init__.py` (empty)
- Create: `.gitignore`

- [ ] **Step 1: Create the root `.gitignore`**

Create `.gitignore` (project root) with:

```
# Python
__pycache__/
*.py[cod]
*$py.class
.venv/
.pytest_cache/
.ruff_cache/
.mypy_cache/
dist/
build/
*.egg-info/

# Env files (only .env.example is tracked)
.env
.env.*
!.env.example

# IDE
.idea/
.vscode/
*.swp

# OS
.DS_Store
Thumbs.db

# Project
*.clinlit
docs/diagrams/.tmp/
```

- [ ] **Step 2: Create the backend Python project**

Create `backend/pyproject.toml`:

```toml
[project]
name = "clinlit-backend"
version = "0.1.0"
description = "ClinLit backend — clinical literature review tool"
requires-python = ">=3.12"
dependencies = [
  "fastapi>=0.115.0",
  "uvicorn[standard]>=0.32.0",
  "pydantic>=2.9.0",
  "pydantic-settings>=2.6.0",
  "sqlalchemy[asyncio]>=2.0.36",
  "asyncpg>=0.30.0",
  "alembic>=1.14.0",
  "fastapi-users[sqlalchemy]>=15.0.0",
  "argon2-cffi>=23.1.0",
  "structlog>=24.4.0",
  "redis[hiredis]>=5.2.0",
  "httpx>=0.28.0",
  "itsdangerous>=2.2.0",
]

[dependency-groups]
dev = [
  "pytest>=8.3.0",
  "pytest-asyncio>=0.24.0",
  "ruff>=0.8.0",
  "pytest-cov>=6.0.0",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
addopts = "-ra --strict-markers"

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "N"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

- [ ] **Step 3: Create the `.env.example` template**

Create `backend/.env.example`:

```
# Database
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=clinlit
POSTGRES_USER=clinlit
POSTGRES_PASSWORD=changeme

# Redis
REDIS_HOST=redis
REDIS_PORT=6379

# Auth / sessions
SECRET_KEY=change-me-to-a-long-random-string
CSRF_SECRET=change-me-to-another-long-random-string

# App
LOG_LEVEL=INFO
ENVIRONMENT=development
```

- [ ] **Step 4: Create the `app/__init__.py` package marker**

Create `backend/app/__init__.py` as an empty file.

- [ ] **Step 5: Install dependencies and verify lockfile**

Run from `backend/`:
```
uv sync
```

Expected: creates `.venv/` and `uv.lock`; reports all deps resolved. If it fails with a Python version mismatch, ensure Python 3.12 is installed and `uv` picks it up via `uv python pin 3.12`.

- [ ] **Step 6: Commit**

```
git add .gitignore backend/pyproject.toml backend/.env.example backend/app/__init__.py backend/uv.lock
git commit -m "module1: scaffold backend project with uv + .gitignore"
```

---

## Task 2: Settings module (Pydantic Settings v2)

**Files:**
- Create: `backend/app/core/__init__.py`
- Create: `backend/app/core/settings.py`
- Create: `backend/tests/__init__.py`
- Create: `backend/tests/conftest.py` (minimal — expand in later tasks)
- Create: `backend/tests/test_settings.py`

- [ ] **Step 1: Create empty package markers**

Create empty files:
- `backend/app/core/__init__.py`
- `backend/tests/__init__.py`

- [ ] **Step 2: Write the failing settings test**

Create `backend/tests/conftest.py`:

```python
import os

import pytest


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Ensure tests don't accidentally read the developer's real .env."""
    for var in [
        "POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB",
        "POSTGRES_USER", "POSTGRES_PASSWORD",
        "REDIS_HOST", "REDIS_PORT",
        "SECRET_KEY", "CSRF_SECRET",
        "LOG_LEVEL", "ENVIRONMENT",
    ]:
        monkeypatch.delenv(var, raising=False)
```

Create `backend/tests/test_settings.py`:

```python
import pytest

from app.core.settings import Settings


def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "db.local")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    monkeypatch.setenv("POSTGRES_DB", "test_db")
    monkeypatch.setenv("POSTGRES_USER", "tester")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    monkeypatch.setenv("REDIS_HOST", "redis.local")
    monkeypatch.setenv("REDIS_PORT", "6380")
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

    s = Settings()

    assert s.postgres_host == "db.local"
    assert s.postgres_port == 5433
    assert s.postgres_dsn == "postgresql+asyncpg://tester:secret@db.local:5433/test_db"
    assert s.redis_url == "redis://redis.local:6380/0"
    assert s.environment == "development"  # default


def test_settings_rejects_short_secret(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "x")
    monkeypatch.setenv("POSTGRES_DB", "x")
    monkeypatch.setenv("POSTGRES_USER", "x")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x")
    monkeypatch.setenv("SECRET_KEY", "tooshort")
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

    with pytest.raises(ValueError):
        Settings()
```

- [ ] **Step 3: Run the test (expect failure)**

```
cd backend
uv run pytest tests/test_settings.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.core.settings'`.

- [ ] **Step 4: Implement `app/core/settings.py`**

Create `backend/app/core/settings.py`:

```python
"""Application settings loaded from environment in priority order: env vars → Docker secrets → .env.local."""

from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Single settings resolver for the whole app."""

    model_config = SettingsConfigDict(
        env_file=".env.local",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    postgres_host: str
    postgres_port: int = 5432
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr

    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 0

    secret_key: SecretStr
    csrf_secret: SecretStr

    log_level: str = "INFO"
    environment: str = Field(default="development", pattern="^(development|production|test)$")

    @field_validator("secret_key", "csrf_secret")
    @classmethod
    def _enforce_secret_length(cls, v: SecretStr) -> SecretStr:
        if len(v.get_secret_value()) < 32:
            raise ValueError("must be at least 32 characters")
        return v

    @property
    def postgres_dsn(self) -> str:
        pwd = self.postgres_password.get_secret_value()
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{pwd}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

- [ ] **Step 5: Run the test (expect pass)**

```
uv run pytest tests/test_settings.py -v
```

Expected: 2 passed.

- [ ] **Step 6: Commit**

```
git add backend/app/core/__init__.py backend/app/core/settings.py backend/tests/__init__.py backend/tests/conftest.py backend/tests/test_settings.py
git commit -m "module1: settings: load + validate via Pydantic Settings v2"
```

---

## Task 3: Structured logging + request-ID middleware

**Files:**
- Create: `backend/app/core/logging.py`
- Create: `backend/app/core/request_id.py`
- Create: `backend/tests/test_logging.py`

- [ ] **Step 1: Write the failing logging test**

Create `backend/tests/test_logging.py`:

```python
import json
import logging

import structlog

from app.core.logging import configure_logging


def test_logging_emits_json(capsys):
    configure_logging(level="INFO")
    log = structlog.get_logger("test")
    log.info("hello", user_id="u-1")

    captured = capsys.readouterr()
    line = captured.out.strip().splitlines()[-1]
    payload = json.loads(line)

    assert payload["event"] == "hello"
    assert payload["user_id"] == "u-1"
    assert payload["level"] == "info"
    assert "timestamp" in payload


def test_logging_respects_level(capsys):
    configure_logging(level="WARNING")
    log = structlog.get_logger("test")
    log.info("ignored")
    log.warning("kept")

    captured = capsys.readouterr().out
    assert "ignored" not in captured
    assert "kept" in captured
```

- [ ] **Step 2: Run the test (expect failure)**

```
uv run pytest tests/test_logging.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.core.logging'`.

- [ ] **Step 3: Implement `app/core/logging.py`**

Create `backend/app/core/logging.py`:

```python
"""structlog configuration. Call configure_logging() once at app startup."""

import logging
import sys

import structlog


def configure_logging(level: str = "INFO") -> None:
    """Configure structlog to emit JSON to stdout at the given level."""
    log_level = getattr(logging, level.upper(), logging.INFO)

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
        force=True,
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
```

- [ ] **Step 4: Run the test (expect pass)**

```
uv run pytest tests/test_logging.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Implement the request-ID middleware**

Create `backend/app/core/request_id.py`:

```python
"""ASGI middleware that ensures every request has an X-Request-ID and binds it to structlog context."""

import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-ID"


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        request.state.request_id = request_id
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.clear_contextvars()
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
```

- [ ] **Step 6: Commit**

```
git add backend/app/core/logging.py backend/app/core/request_id.py backend/tests/test_logging.py
git commit -m "module1: core: structlog + X-Request-ID middleware"
```

---

## Task 4: Async database engine and session

**Files:**
- Create: `backend/app/core/db.py`
- Create: `backend/tests/test_db.py`

- [ ] **Step 1: Write the failing db test**

Create `backend/tests/test_db.py`:

```python
import pytest
from sqlalchemy import text

from app.core.db import Base, get_engine, get_session_factory


@pytest.mark.asyncio
async def test_engine_executes_select_one(monkeypatch):
    # Use SQLite in-memory for this unit test; integration test in test_health hits real Postgres
    monkeypatch.setenv("POSTGRES_HOST", "x")
    monkeypatch.setenv("POSTGRES_DB", "x")
    monkeypatch.setenv("POSTGRES_USER", "x")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x" * 8)
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

    from app.core.settings import get_settings
    get_settings.cache_clear()

    engine = get_engine("sqlite+aiosqlite:///:memory:")
    SessionFactory = get_session_factory(engine)

    async with SessionFactory() as session:
        result = await session.execute(text("SELECT 1"))
        assert result.scalar_one() == 1


def test_base_is_declarative():
    # Base should be a SQLAlchemy DeclarativeBase
    from sqlalchemy.orm import DeclarativeBase
    assert issubclass(Base, DeclarativeBase)
```

Add `aiosqlite` to dev deps:

```
cd backend
uv add --dev aiosqlite
```

- [ ] **Step 2: Run the test (expect failure)**

```
uv run pytest tests/test_db.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.core.db'`.

- [ ] **Step 3: Implement `app/core/db.py`**

Create `backend/app/core/db.py`:

```python
"""Async SQLAlchemy engine, session factory, and FastAPI dependency."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.settings import get_settings


class Base(DeclarativeBase):
    """Declarative base for every ORM model."""


def get_engine(dsn: str | None = None) -> AsyncEngine:
    """Build an async engine. If dsn is None, derive from settings."""
    if dsn is None:
        dsn = get_settings().postgres_dsn
    return create_async_engine(dsn, pool_pre_ping=True, future=True)


def get_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


# Module-level singletons; main.py wires them at startup.
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_db() -> None:
    global _engine, _session_factory
    _engine = get_engine()
    _session_factory = get_session_factory(_engine)


async def shutdown_db() -> None:
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency that yields a request-scoped AsyncSession."""
    if _session_factory is None:
        raise RuntimeError("DB not initialized — call init_db() at startup")
    async with _session_factory() as session:
        yield session
```

- [ ] **Step 4: Run the test (expect pass)**

```
uv run pytest tests/test_db.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```
git add backend/app/core/db.py backend/tests/test_db.py backend/pyproject.toml backend/uv.lock
git commit -m "module1: core: async SQLAlchemy engine + session factory"
```

---

## Task 5: Redis client factory

**Files:**
- Create: `backend/app/core/redis.py`

- [ ] **Step 1: Implement `app/core/redis.py`**

This is a thin wrapper; behavior is provided by `redis-py`. No unit test (covered by integration test in Task 7).

Create `backend/app/core/redis.py`:

```python
"""Async Redis client factory. Used later by rate limiters and Dramatiq."""

import redis.asyncio as aioredis

from app.core.settings import get_settings

_client: aioredis.Redis | None = None


def init_redis() -> None:
    global _client
    _client = aioredis.from_url(get_settings().redis_url, decode_responses=True)


async def shutdown_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def get_redis() -> aioredis.Redis:
    if _client is None:
        raise RuntimeError("Redis not initialized — call init_redis() at startup")
    return _client
```

- [ ] **Step 2: Commit**

```
git add backend/app/core/redis.py
git commit -m "module1: core: async Redis client factory"
```

---

## Task 6: FastAPI app skeleton + health endpoints

**Files:**
- Create: `backend/app/api/__init__.py`
- Create: `backend/app/api/health.py`
- Create: `backend/app/main.py`
- Create: `backend/tests/test_health.py`

- [ ] **Step 1: Write the failing health-endpoint test**

Create `backend/tests/test_health.py`:

```python
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.fixture
async def client(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "x")
    monkeypatch.setenv("POSTGRES_DB", "x")
    monkeypatch.setenv("POSTGRES_USER", "x")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x" * 8)
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

    from app.core.settings import get_settings
    get_settings.cache_clear()

    app = create_app(init_infra=False)  # skip DB/Redis for this unit test
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_health_returns_ok(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_health_attaches_request_id(client):
    response = await client.get("/health")
    assert "X-Request-ID" in response.headers
    assert len(response.headers["X-Request-ID"]) > 0


@pytest.mark.asyncio
async def test_health_echoes_supplied_request_id(client):
    response = await client.get("/health", headers={"X-Request-ID": "test-123"})
    assert response.headers["X-Request-ID"] == "test-123"
```

- [ ] **Step 2: Run the test (expect failure)**

```
uv run pytest tests/test_health.py -v
```

Expected: `ModuleNotFoundError: No module named 'app.main'`.

- [ ] **Step 3: Implement the health router**

Create `backend/app/api/__init__.py` as an empty file.

Create `backend/app/api/health.py`:

```python
"""Liveness + readiness endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.redis import get_redis

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness — process is up."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Readiness — DB and Redis are reachable."""
    await db.execute(text("SELECT 1"))
    redis = get_redis()
    await redis.ping()
    return {"status": "ready"}
```

- [ ] **Step 4: Implement the app factory**

Create `backend/app/main.py`:

```python
"""FastAPI application factory."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from app.api.health import router as health_router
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
    app.add_middleware(RequestIDMiddleware)
    app.include_router(health_router)
    return app


app = create_app()
```

- [ ] **Step 5: Run the test (expect pass)**

```
uv run pytest tests/test_health.py -v
```

Expected: 3 passed.

- [ ] **Step 6: Commit**

```
git add backend/app/api/__init__.py backend/app/api/health.py backend/app/main.py backend/tests/test_health.py
git commit -m "module1: app: FastAPI factory + /health + /ready endpoints"
```

---

## Task 7: Alembic setup + baseline migration

**Files:**
- Create: `backend/alembic.ini`
- Create: `backend/alembic/env.py`
- Create: `backend/alembic/script.py.mako`
- Create: `backend/alembic/versions/0001_baseline.py` (generated by autogenerate)
- Create: `backend/app/auth/__init__.py` (empty for now; models go in next task)
- Create: `backend/app/audit/__init__.py` (empty for now)

- [ ] **Step 1: Initialize Alembic**

From `backend/`:

```
uv run alembic init -t async alembic
```

Expected: creates `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, `alembic/versions/`.

- [ ] **Step 2: Configure `alembic.ini`**

Edit `backend/alembic.ini`: set `sqlalchemy.url` to a placeholder (real URL comes from settings via env.py):

```
sqlalchemy.url = postgresql+asyncpg://placeholder
```

Also set:
```
script_location = alembic
```

Leave everything else default.

- [ ] **Step 3: Wire `alembic/env.py` to use settings + Base.metadata**

Replace `backend/alembic/env.py` with:

```python
"""Alembic env using app settings and Base metadata."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.db import Base
from app.core.settings import get_settings

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", get_settings().postgres_dsn)

# Import all models so Base.metadata sees them.
from app.audit import models as _audit_models  # noqa: F401
from app.auth import models as _auth_models  # noqa: F401

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        future=True,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
```

- [ ] **Step 4: Create empty package markers for auth + audit**

Create empty files:
- `backend/app/auth/__init__.py`
- `backend/app/audit/__init__.py`

(Models land in Tasks 8 + 11; this is so the env.py imports above don't error in the next step's smoke test.)

Temporarily make `app/audit/models.py` and `app/auth/models.py` empty placeholders so import works:

Create `backend/app/audit/models.py` (empty for now):
```python
# Models added in Task 11.
```

Create `backend/app/auth/models.py` (empty for now):
```python
# Models added in Task 8.
```

- [ ] **Step 5: Commit Alembic scaffold**

```
git add backend/alembic.ini backend/alembic/ backend/app/auth/__init__.py backend/app/auth/models.py backend/app/audit/__init__.py backend/app/audit/models.py
git commit -m "module1: alembic: async env wired to app.core.db.Base"
```

---

## Task 8: User model + auth schemas

**Files:**
- Modify: `backend/app/auth/models.py` (replace placeholder)
- Create: `backend/app/auth/schemas.py`

- [ ] **Step 1: Replace `app/auth/models.py` with the User model**

```python
"""User SQLAlchemy model. Backs fastapi-users SQLAlchemy adapter."""

from enum import Enum

from fastapi_users.db import SQLAlchemyBaseUserTableUUID
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"


class User(SQLAlchemyBaseUserTableUUID, Base):
    """fastapi-users provides id (UUID), email, hashed_password, is_active, is_superuser, is_verified."""

    __tablename__ = "user"

    role: Mapped[str] = mapped_column(
        String(16), nullable=False, default=UserRole.USER.value, server_default=UserRole.USER.value
    )
```

- [ ] **Step 2: Create the auth schemas**

Create `backend/app/auth/schemas.py`:

```python
"""Pydantic schemas for user IO."""

import uuid

from fastapi_users import schemas


class UserRead(schemas.BaseUser[uuid.UUID]):
    role: str = "user"


class UserCreate(schemas.BaseUserCreate):
    pass


class UserUpdate(schemas.BaseUserUpdate):
    pass
```

- [ ] **Step 3: Generate the baseline migration**

This step requires a running Postgres. Start one ephemerally:

```
docker run -d --name clinlit-pg-tmp -e POSTGRES_PASSWORD=secret -e POSTGRES_USER=clinlit -e POSTGRES_DB=clinlit -p 5432:5432 postgres:16-alpine
```

Wait ~3 seconds for Postgres to start.

Create `backend/.env.local` (gitignored) so Pydantic Settings picks up the values regardless of shell:

```
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=clinlit
POSTGRES_USER=clinlit
POSTGRES_PASSWORD=secret
SECRET_KEY=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
CSRF_SECRET=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
```

From `backend/`:

```
uv run alembic revision --autogenerate -m "baseline_users"
```

Verify the generated `backend/alembic/versions/<hash>_baseline_users.py` contains a `create_table('user', ...)` call. Rename the file to `0001_baseline.py` for ordering clarity (keep the autogenerated revision hash inside the file).

- [ ] **Step 4: Apply the migration to verify it runs**

From `backend/`:

```
uv run alembic upgrade head
```

Expected: applies 0001_baseline, prints `Running upgrade ...`.

Verify by connecting:
```
docker exec clinlit-pg-tmp psql -U clinlit -d clinlit -c "\dt"
```

Expected: table `user` and `alembic_version` exist.

Stop the temporary container:
```
docker stop clinlit-pg-tmp
docker rm clinlit-pg-tmp
```

Leave `backend/.env.local` in place — it's needed in Task 11 step 5 too, and it's gitignored.

- [ ] **Step 5: Commit**

```
git add backend/app/auth/models.py backend/app/auth/schemas.py backend/alembic/versions/0001_baseline.py
git commit -m "module1: auth: User model + baseline migration"
```

---

## Task 9: fastapi-users wiring (router + manager + deps)

**Files:**
- Create: `backend/app/auth/manager.py`
- Create: `backend/app/auth/deps.py`
- Create: `backend/app/auth/router.py`
- Modify: `backend/app/main.py` (mount auth routers)
- Create: `backend/tests/test_auth.py`

- [ ] **Step 1: Implement the UserManager**

Create `backend/app/auth/manager.py`:

```python
"""fastapi-users UserManager — central place for user lifecycle hooks."""

import uuid
from collections.abc import AsyncIterator

import structlog
from fastapi import Depends
from fastapi_users import BaseUserManager, UUIDIDMixin
from fastapi_users.db import SQLAlchemyUserDatabase
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.core.db import get_db
from app.core.settings import get_settings

log = structlog.get_logger(__name__)


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    reset_password_token_secret = get_settings().secret_key.get_secret_value()
    verification_token_secret = get_settings().secret_key.get_secret_value()

    async def on_after_register(self, user: User, request=None) -> None:
        log.info("user_registered", user_id=str(user.id), email=user.email)


async def get_user_db(session: AsyncSession = Depends(get_db)) -> AsyncIterator[SQLAlchemyUserDatabase]:
    yield SQLAlchemyUserDatabase(session, User)


async def get_user_manager(
    user_db: SQLAlchemyUserDatabase = Depends(get_user_db),
) -> AsyncIterator[UserManager]:
    yield UserManager(user_db)
```

- [ ] **Step 2: Implement the auth dependencies**

Create `backend/app/auth/deps.py`:

```python
"""FastAPI dependencies: current_user, require_admin, fastapi_users instance, auth backend."""

import uuid

from fastapi import Depends, HTTPException, status
from fastapi_users import FastAPIUsers
from fastapi_users.authentication import (
    AuthenticationBackend,
    CookieTransport,
    JWTStrategy,
)

from app.auth.manager import get_user_manager
from app.auth.models import User, UserRole
from app.core.settings import get_settings

SESSION_LIFETIME_SECONDS = 60 * 60 * 24 * 7  # 7 days


cookie_transport = CookieTransport(
    cookie_name="clinlit_session",
    cookie_max_age=SESSION_LIFETIME_SECONDS,
    cookie_httponly=True,
    cookie_secure=False,  # set True in production via env override
    cookie_samesite="lax",
)


def get_jwt_strategy() -> JWTStrategy:
    return JWTStrategy(
        secret=get_settings().secret_key.get_secret_value(),
        lifetime_seconds=SESSION_LIFETIME_SECONDS,
    )


auth_backend = AuthenticationBackend(
    name="cookie-jwt",
    transport=cookie_transport,
    get_strategy=get_jwt_strategy,
)

fastapi_users = FastAPIUsers[User, uuid.UUID](get_user_manager, [auth_backend])

current_active_user = fastapi_users.current_user(active=True)


def require_admin(user: User = Depends(current_active_user)) -> User:
    if user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="admin required")
    return user
```

- [ ] **Step 3: Mount the auth routers**

Create `backend/app/auth/router.py`:

```python
"""Bundles all fastapi-users routers in one place; main.py includes this."""

from fastapi import APIRouter

from app.auth.deps import auth_backend, fastapi_users
from app.auth.schemas import UserCreate, UserRead, UserUpdate

router = APIRouter()
router.include_router(
    fastapi_users.get_auth_router(auth_backend), prefix="/auth", tags=["auth"]
)
router.include_router(
    fastapi_users.get_register_router(UserRead, UserCreate),
    prefix="/auth",
    tags=["auth"],
)
router.include_router(
    fastapi_users.get_users_router(UserRead, UserUpdate),
    prefix="/users",
    tags=["users"],
)
```

- [ ] **Step 4: Mount the auth router in main.py**

Edit `backend/app/main.py` — replace the `app.include_router(health_router)` line with:

```python
    from app.auth.router import router as auth_router
    app.include_router(health_router)
    app.include_router(auth_router)
```

- [ ] **Step 5: Write the integration test for register + login + current-user**

Create `backend/tests/test_auth.py`:

```python
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.db import Base
import app.core.db as db_module
from app.main import create_app


@pytest.fixture
async def client(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "x")
    monkeypatch.setenv("POSTGRES_DB", "x")
    monkeypatch.setenv("POSTGRES_USER", "x")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x" * 8)
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

    from app.core.settings import get_settings
    get_settings.cache_clear()

    # Build an in-memory SQLite engine and patch the db module's globals.
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    db_module._engine = engine
    db_module._session_factory = async_sessionmaker(engine, expire_on_commit=False)

    app = create_app(init_infra=False)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    await engine.dispose()
    db_module._engine = None
    db_module._session_factory = None


@pytest.mark.asyncio
async def test_register_then_login_then_me(client):
    register = await client.post(
        "/auth/register",
        json={"email": "alice@example.com", "password": "correct horse battery staple"},
    )
    assert register.status_code == 201

    login = await client.post(
        "/auth/login",
        data={"username": "alice@example.com", "password": "correct horse battery staple"},
    )
    assert login.status_code == 204
    assert "clinlit_session" in login.cookies

    me = await client.get("/users/me", cookies=login.cookies)
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"
    assert me.json()["role"] == "user"


@pytest.mark.asyncio
async def test_login_with_wrong_password_fails(client):
    await client.post(
        "/auth/register",
        json={"email": "bob@example.com", "password": "right-password-1234"},
    )
    bad = await client.post(
        "/auth/login",
        data={"username": "bob@example.com", "password": "wrong-password"},
    )
    assert bad.status_code == 400
```

- [ ] **Step 6: Run the auth test (expect pass)**

```
uv run pytest tests/test_auth.py -v
```

Expected: 2 passed.

- [ ] **Step 7: Commit**

```
git add backend/app/auth/manager.py backend/app/auth/deps.py backend/app/auth/router.py backend/app/main.py backend/tests/test_auth.py
git commit -m "module1: auth: fastapi-users router with cookie+JWT backend"
```

---

## Task 10: CSRF synchronizer-token middleware

**Files:**
- Create: `backend/app/auth/csrf.py`
- Modify: `backend/app/main.py` (add CSRF middleware)
- Create: `backend/tests/test_csrf.py`

- [ ] **Step 1: Write the failing CSRF test**

Create `backend/tests/test_csrf.py`:

```python
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.fixture
async def client(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "x")
    monkeypatch.setenv("POSTGRES_DB", "x")
    monkeypatch.setenv("POSTGRES_USER", "x")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x" * 8)
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

    from app.core.settings import get_settings
    get_settings.cache_clear()

    app = create_app(init_infra=False)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_get_request_does_not_require_csrf(client):
    response = await client.get("/health")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_post_without_csrf_token_rejected(client):
    # POST to any state-changing endpoint without an X-CSRF-Token header
    response = await client.post("/auth/register", json={"email": "x@x.com", "password": "abcdefghij"})
    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF token missing or invalid"


@pytest.mark.asyncio
async def test_get_sets_csrf_cookie_and_post_with_matching_header_succeeds(client):
    # First GET issues the CSRF cookie.
    get_resp = await client.get("/health")
    csrf_token = get_resp.cookies.get("clinlit_csrf")
    assert csrf_token is not None

    # Now POST with matching header (but no auth — we just want past CSRF, not auth).
    # The auth router will reject for other reasons; we assert it gets past CSRF (i.e. NOT 403 with our CSRF message).
    post_resp = await client.post(
        "/auth/register",
        json={"email": "y@y.com", "password": "abcdefghij"},
        headers={"X-CSRF-Token": csrf_token},
        cookies={"clinlit_csrf": csrf_token},
    )
    assert post_resp.status_code != 403 or post_resp.json().get("detail") != "CSRF token missing or invalid"
```

- [ ] **Step 2: Run the test (expect failure)**

```
uv run pytest tests/test_csrf.py -v
```

Expected: failures — CSRF middleware doesn't exist yet, so POST requests are not rejected.

- [ ] **Step 3: Implement the CSRF middleware**

Create `backend/app/auth/csrf.py`:

```python
"""Synchronizer-token CSRF middleware.

On any safe request (GET/HEAD/OPTIONS), issue a CSRF token cookie if one is not present.
On any unsafe request (POST/PUT/PATCH/DELETE), require the cookie and an X-CSRF-Token header to match.
"""

import secrets

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

CSRF_COOKIE_NAME = "clinlit_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method in SAFE_METHODS:
            response = await call_next(request)
            if CSRF_COOKIE_NAME not in request.cookies:
                token = secrets.token_urlsafe(32)
                response.set_cookie(
                    CSRF_COOKIE_NAME,
                    token,
                    httponly=False,  # readable by JS so the SPA can echo it in the header
                    secure=False,    # production override via reverse proxy or env
                    samesite="lax",
                    max_age=60 * 60 * 24 * 7,
                )
            return response

        cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
        header_token = request.headers.get(CSRF_HEADER_NAME)
        if not cookie_token or not header_token or not secrets.compare_digest(cookie_token, header_token):
            return JSONResponse(
                status_code=403,
                content={"detail": "CSRF token missing or invalid"},
            )
        return await call_next(request)
```

- [ ] **Step 4: Mount the CSRF middleware in main.py**

Edit `backend/app/main.py` — add the CSRF middleware after RequestIDMiddleware:

```python
    from app.auth.csrf import CSRFMiddleware
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(CSRFMiddleware)
```

(Middleware in Starlette applies in *reverse* order of registration — RequestID wraps CSRF, so request IDs are bound before CSRF runs and visible in CSRF rejection logs.)

- [ ] **Step 5: Update the existing auth test to send CSRF token**

The auth test from Task 9 now needs to round-trip CSRF. Edit `backend/tests/test_auth.py` — change both POST calls to first GET `/health` to obtain the cookie, then send the header:

Replace the body of `test_register_then_login_then_me` with:

```python
    # Bootstrap CSRF cookie via a safe GET
    bootstrap = await client.get("/health")
    csrf = bootstrap.cookies["clinlit_csrf"]
    headers = {"X-CSRF-Token": csrf}

    register = await client.post(
        "/auth/register",
        json={"email": "alice@example.com", "password": "correct horse battery staple"},
        headers=headers,
        cookies={"clinlit_csrf": csrf},
    )
    assert register.status_code == 201

    login = await client.post(
        "/auth/login",
        data={"username": "alice@example.com", "password": "correct horse battery staple"},
        headers=headers,
        cookies={"clinlit_csrf": csrf},
    )
    assert login.status_code == 204
    assert "clinlit_session" in login.cookies

    me = await client.get("/users/me", cookies={**login.cookies, "clinlit_csrf": csrf})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"
    assert me.json()["role"] == "user"
```

Replace the body of `test_login_with_wrong_password_fails` with:

```python
    bootstrap = await client.get("/health")
    csrf = bootstrap.cookies["clinlit_csrf"]
    headers = {"X-CSRF-Token": csrf}
    cookies = {"clinlit_csrf": csrf}

    await client.post(
        "/auth/register",
        json={"email": "bob@example.com", "password": "right-password-1234"},
        headers=headers,
        cookies=cookies,
    )
    bad = await client.post(
        "/auth/login",
        data={"username": "bob@example.com", "password": "wrong-password"},
        headers=headers,
        cookies=cookies,
    )
    assert bad.status_code == 400
```

- [ ] **Step 6: Run both auth + csrf tests (expect pass)**

```
uv run pytest tests/test_auth.py tests/test_csrf.py -v
```

Expected: 5 passed total.

- [ ] **Step 7: Commit**

```
git add backend/app/auth/csrf.py backend/app/main.py backend/tests/test_auth.py backend/tests/test_csrf.py
git commit -m "module1: auth: synchronizer-token CSRF middleware"
```

---

## Task 11: AuditEvent model + writer

**Files:**
- Modify: `backend/app/audit/models.py` (replace placeholder)
- Create: `backend/app/audit/writer.py`
- Create: `backend/tests/test_audit.py`
- Create: `backend/alembic/versions/0002_audit_events.py` (autogenerated)

- [ ] **Step 1: Replace `app/audit/models.py` with the AuditEvent model**

```python
"""AuditEvent — immutable record of every human/AI/system state change."""

import uuid
from datetime import datetime
from enum import Enum

from sqlalchemy import JSON, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class AuditSource(str, Enum):
    HUMAN = "human"
    AI = "ai"
    SYSTEM = "system"


class AuditEvent(Base):
    __tablename__ = "audit_event"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
```

- [ ] **Step 2: Implement the writer**

Create `backend/app/audit/writer.py`:

```python
"""Audit-event writer. The ONLY place anything writes to audit_event."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.models import AuditEvent, AuditSource


async def record(
    db: AsyncSession,
    *,
    entity_type: str,
    entity_id: str,
    action: str,
    source: AuditSource,
    user_id: uuid.UUID | None = None,
    before: dict | None = None,
    after: dict | None = None,
    request_id: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        user_id=user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        before=before,
        after=after,
        source=source.value,
        request_id=request_id,
    )
    db.add(event)
    await db.flush()
    return event
```

- [ ] **Step 3: Write the audit-writer test**

Create `backend/tests/test_audit.py`:

```python
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.audit.models import AuditEvent, AuditSource
from app.audit.writer import record
from app.core.db import Base


@pytest.fixture
async def session(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "x")
    monkeypatch.setenv("POSTGRES_DB", "x")
    monkeypatch.setenv("POSTGRES_USER", "x")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x" * 8)
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

    from app.core.settings import get_settings
    get_settings.cache_clear()

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest.mark.asyncio
async def test_record_persists_audit_event(session):
    event = await record(
        session,
        entity_type="screening_decision",
        entity_id="dec-1",
        action="created",
        source=AuditSource.AI,
        before=None,
        after={"decision": "include", "confidence": 0.92},
        request_id="req-abc",
    )
    await session.commit()

    fetched = (await session.execute(select(AuditEvent).where(AuditEvent.id == event.id))).scalar_one()
    assert fetched.entity_type == "screening_decision"
    assert fetched.action == "created"
    assert fetched.source == "ai"
    assert fetched.after == {"decision": "include", "confidence": 0.92}
    assert fetched.request_id == "req-abc"


@pytest.mark.asyncio
async def test_record_accepts_null_user_id_for_system_events(session):
    event = await record(
        session,
        entity_type="search_run",
        entity_id="run-1",
        action="started_by_scheduler",
        source=AuditSource.SYSTEM,
    )
    await session.commit()
    assert event.user_id is None
    assert event.before is None
    assert event.after is None
```

- [ ] **Step 4: Run the audit test (expect pass)**

```
uv run pytest tests/test_audit.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Generate the audit_event migration**

Run a temporary Postgres (same as Task 8 step 3) — `backend/.env.local` from Task 8 is still in place. From `backend/`:

```
uv run alembic revision --autogenerate -m "audit_events"
```

Rename the generated file to `0002_audit_events.py`. Verify it contains a `create_table('audit_event', ...)` call with an FK to `user.id`.

Apply it:
```
uv run alembic upgrade head
```

Stop the temp container:
```
docker stop clinlit-pg-tmp
docker rm clinlit-pg-tmp
```

- [ ] **Step 6: Commit**

```
git add backend/app/audit/models.py backend/app/audit/writer.py backend/tests/test_audit.py backend/alembic/versions/0002_audit_events.py
git commit -m "module1: audit: AuditEvent model + record() writer + migration"
```

---

## Task 12: Backend Dockerfile

**Files:**
- Create: `backend/Dockerfile`

- [ ] **Step 1: Create the backend Dockerfile**

Create `backend/Dockerfile`:

```dockerfile
# syntax=docker/dockerfile:1.7
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv

# uv binary
COPY --from=ghcr.io/astral-sh/uv:0.5.4 /uv /uvx /usr/local/bin/

WORKDIR /app

# Install deps first for layer caching
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 2: Build the image locally to verify**

```
cd backend
docker build -t clinlit-backend:dev .
```

Expected: image builds successfully. (Build may take a few minutes on first run as base layers download.)

- [ ] **Step 3: Commit**

```
git add backend/Dockerfile
git commit -m "module1: backend: Dockerfile"
```

---

## Task 13: Docker Compose stack

**Files:**
- Create: `docker-compose.yml`
- Create: `docker-compose.dev.yml`

- [ ] **Step 1: Create the base compose file**

Create `docker-compose.yml` (project root):

```yaml
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-clinlit}
      POSTGRES_USER: ${POSTGRES_USER:-clinlit}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-clinlit} -d ${POSTGRES_DB:-clinlit}"]
      interval: 5s
      timeout: 3s
      retries: 10

  redis:
    image: redis:7-alpine
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 10

  web:
    build:
      context: ./backend
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    environment:
      POSTGRES_HOST: postgres
      POSTGRES_PORT: 5432
      POSTGRES_DB: ${POSTGRES_DB:-clinlit}
      POSTGRES_USER: ${POSTGRES_USER:-clinlit}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}
      REDIS_HOST: redis
      REDIS_PORT: 6379
      SECRET_KEY: ${SECRET_KEY:?SECRET_KEY is required}
      CSRF_SECRET: ${CSRF_SECRET:?CSRF_SECRET is required}
      LOG_LEVEL: ${LOG_LEVEL:-INFO}
      ENVIRONMENT: ${ENVIRONMENT:-development}
    ports:
      - "8000:8000"
    command:
      - sh
      - -c
      - "uv run alembic upgrade head && uv run uvicorn app.main:app --host 0.0.0.0 --port 8000"

volumes:
  pgdata:
```

- [ ] **Step 2: Create the dev override**

Create `docker-compose.dev.yml`:

```yaml
services:
  web:
    volumes:
      - ./backend/app:/app/app
      - ./backend/alembic:/app/alembic
    command:
      - sh
      - -c
      - "uv run alembic upgrade head && uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
```

- [ ] **Step 3: Test the stack end-to-end**

Create a `.env` file in the project root (gitignored — for local testing only):

```
POSTGRES_PASSWORD=devpassword
SECRET_KEY=devkey-aaaaaaaaaaaaaaaaaaaaaaaaaaaa
CSRF_SECRET=devkey-bbbbbbbbbbbbbbbbbbbbbbbbbbbb
```

Start the stack:

```
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Wait until you see `Uvicorn running on http://0.0.0.0:8000`. In another shell:

```
curl http://localhost:8000/health
```

Expected: `{"status":"ok"}` and an `X-Request-ID` header in the response.

```
curl http://localhost:8000/ready
```

Expected: `{"status":"ready"}` (both DB and Redis pinged).

Stop the stack with Ctrl+C, then:

```
docker compose down -v
```

(The `-v` cleans the volume so the next person starting from scratch gets a clean DB.)

- [ ] **Step 4: Commit**

```
git add docker-compose.yml docker-compose.dev.yml
git commit -m "module1: docker compose stack (web + postgres + redis)"
```

---

## Task 14: README + setup documentation

**Files:**
- Create: `README.md`
- Create: `docs/setup.md`

- [ ] **Step 1: Write the README**

Create `README.md` (project root):

```markdown
# ClinLit

Clinical literature review web app. PRISMA-compliant, AI-assisted, source-agnostic.

**Status:** Module 1 (Foundation) implemented. See [`docs/superpowers/specs/2026-05-19-clinlit-architecture-design.md`](docs/superpowers/specs/2026-05-19-clinlit-architecture-design.md) for the architecture and [`docs/superpowers/plans/`](docs/superpowers/plans/) for per-module implementation plans.

## Quick start

```
# Bash / macOS / Linux
cp backend/.env.example .env

# PowerShell
Copy-Item backend\.env.example .env
```

Edit `.env`: set strong `POSTGRES_PASSWORD`, `SECRET_KEY` (>=32 chars), `CSRF_SECRET` (>=32 chars). Then:

```
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Then visit http://localhost:8000/health (expect `{"status":"ok"}`).

## Running tests

```
cd backend
uv sync
uv run pytest -v
```

## Documentation

- [`docs/setup.md`](docs/setup.md) — full setup including API keys (PubMed, Semantic Scholar, Unpaywall, Anthropic) — needed in later modules.
- [`docs/superpowers/specs/`](docs/superpowers/specs/) — architecture spec.
- [`docs/superpowers/plans/`](docs/superpowers/plans/) — per-module implementation plans.
- [`docs/diagrams/`](docs/diagrams/) — visual architecture diagrams.
```

- [ ] **Step 2: Write `docs/setup.md`**

Create `docs/setup.md`:

```markdown
# ClinLit Setup

## Prerequisites
- Docker + Docker Compose v2.
- (For local backend dev outside Docker) Python 3.12 + `uv`.

## Environment variables

ClinLit loads config in this order: env vars → Docker secrets → `.env.local`. Required variables:

| Name | Description | Where to get it |
|---|---|---|
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | Database connection | Choose your own. Password should be strong. |
| `SECRET_KEY` | Session/JWT signing key | At least 32 random chars. `openssl rand -hex 32` |
| `CSRF_SECRET` | CSRF token signing | At least 32 random chars. `openssl rand -hex 32` |
| `LOG_LEVEL` | `DEBUG`/`INFO`/`WARNING`/`ERROR` | Optional; default `INFO` |
| `ENVIRONMENT` | `development`/`production`/`test` | Optional; default `development` |

### External API keys (needed from Module 2 onward — not required for Module 1)

| Name | Description | Where to get it |
|---|---|---|
| `NCBI_API_KEY` | Lifts PubMed E-utilities to 10 req/s (vs 3 req/s) | https://www.ncbi.nlm.nih.gov/account/settings/ |
| `SEMANTIC_SCHOLAR_API_KEY` | Higher rate limits | https://www.semanticscholar.org/product/api |
| `UNPAYWALL_EMAIL` | Polite-pool identifier | Your email; no signup needed |
| `ANTHROPIC_API_KEY` | LLM provider | https://console.anthropic.com/ |

## First-run sequence

1. `cp backend/.env.example .env`
2. Edit `.env`: set strong `POSTGRES_PASSWORD`, `SECRET_KEY`, `CSRF_SECRET`.
3. `docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build`
4. The web container runs `alembic upgrade head` automatically on start.
5. Smoke test: `curl http://localhost:8000/health` → `{"status":"ok"}`.

## Local backend development (outside Docker)

```
cd backend
uv sync
# Start Postgres + Redis only via Docker
docker compose up -d postgres redis
# Point env at localhost
POSTGRES_HOST=localhost REDIS_HOST=localhost POSTGRES_PASSWORD=devpassword SECRET_KEY=$(openssl rand -hex 32) CSRF_SECRET=$(openssl rand -hex 32) uv run alembic upgrade head
POSTGRES_HOST=localhost REDIS_HOST=localhost POSTGRES_PASSWORD=devpassword SECRET_KEY=$(openssl rand -hex 32) CSRF_SECRET=$(openssl rand -hex 32) uv run uvicorn app.main:app --reload
```

## Creating the first user

The first user registers via `POST /auth/register` (CSRF token required). To promote them to `admin`, currently you must do it manually in the DB:

```
docker compose exec postgres psql -U clinlit -d clinlit -c "UPDATE \"user\" SET role='admin' WHERE email='you@example.com';"
```

(An admin-promotion CLI lands in a later module.)
```

- [ ] **Step 3: Commit**

```
git add README.md docs/setup.md
git commit -m "module1: docs: README + setup.md"
```

---

## Task 15: Run the full test suite + smoke test

**Files:** none (verification only).

- [ ] **Step 1: Run the entire test suite**

```
cd backend
uv run pytest -v
```

Expected: all tests pass (settings, logging, db, health, auth, csrf, audit). No skipped tests.

- [ ] **Step 2: Boot the stack and confirm endpoints**

```
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d
sleep 5  # wait for the migration step
curl -i http://localhost:8000/health
curl -i http://localhost:8000/ready
```

Expected:
- `/health` → 200, body `{"status":"ok"}`, `X-Request-ID` header present.
- `/ready` → 200, body `{"status":"ready"}` (proves DB + Redis are reachable).

- [ ] **Step 3: End-to-end register + login**

The auth flow is fully covered by `tests/test_auth.py` running against an in-memory SQLite — this step is a manual sanity check against the *real* Dockerized stack. Easiest cross-platform approach: use FastAPI's auto-generated docs UI at http://localhost:8000/docs.

1. Open http://localhost:8000/docs in a browser.
2. Click the small "Authorize" button — leave blank for now.
3. Find **POST /auth/register**, click "Try it out", body:
   ```json
   {"email": "test@example.com", "password": "abcdefghij1234"}
   ```
   Note: Swagger UI automatically handles the CSRF cookie because it makes a GET first. Expected: 201.
4. Find **POST /auth/login**, body fields:
   - `username`: `test@example.com`
   - `password`: `abcdefghij1234`
   Expected: 204 with `Set-Cookie: clinlit_session=...` visible in the response headers.
5. Find **GET /users/me**, click "Execute". Expected: 200 with the user's email and `"role": "user"`.

If you prefer curl / PowerShell `Invoke-WebRequest`, the same flow works — just ensure you bootstrap the CSRF cookie by hitting `/health` first and echo it in `X-CSRF-Token` on the POSTs.

- [ ] **Step 4: Tear down**

```
docker compose down -v
```

- [ ] **Step 5: Final commit (no code changes — just verification)**

No commit needed. Module 1 is complete.

---

## Module 1 done

Foundation in place:
- ✓ Project scaffold with `uv` and pinned deps.
- ✓ Settings, structured logging, request-ID middleware.
- ✓ Async SQLAlchemy + Postgres + Alembic baseline.
- ✓ Async Redis client factory.
- ✓ FastAPI app skeleton with `/health` + `/ready`.
- ✓ User accounts via `fastapi-users` (register, login, logout, `/users/me`).
- ✓ CSRF synchronizer-token middleware.
- ✓ Immutable `audit_event` table + `record()` writer.
- ✓ Docker Compose stack (web + postgres + redis) that boots clean.
- ✓ README + `setup.md`.
- ✓ Every module has at least one test; full suite green.

Next: **Module 2 — Query + sources + works** (Query AST, PubMed + Semantic Scholar adapters, `works.ingest()` with dedup + relation resolution).
