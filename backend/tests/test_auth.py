import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.core.db as db_module
from app.core.db import Base
from app.main import create_app


@pytest.fixture
async def client(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "x")
    monkeypatch.setenv("POSTGRES_DB", "x")
    monkeypatch.setenv("POSTGRES_USER", "x")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x" * 8)
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    db_module._engine = engine
    db_module._session_factory = async_sessionmaker(engine, expire_on_commit=False)

    app = create_app(init_infra=False)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Bootstrap CSRF cookie via a safe GET so subsequent POSTs pass middleware.
        bootstrap = await ac.get("/health")
        csrf = bootstrap.cookies["clinlit_csrf"]
        ac.headers["X-CSRF-Token"] = csrf
        ac.cookies.set("clinlit_csrf", csrf)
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
    assert register.status_code == 201, register.text

    login = await client.post(
        "/auth/login",
        data={"username": "alice@example.com", "password": "correct horse battery staple"},
    )
    assert login.status_code == 204, login.text
    assert "clinlit_session" in client.cookies

    me = await client.get("/users/me")
    assert me.status_code == 200, me.text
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
