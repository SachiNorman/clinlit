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
    response = await client.post(
        "/auth/register",
        json={"email": "x@x.com", "password": "abcdefghij"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF token missing or invalid"


@pytest.mark.asyncio
async def test_csrf_rejection_still_carries_request_id(client):
    # RequestIDMiddleware must wrap CSRFMiddleware: even a 403 from CSRF
    # has to carry X-Request-ID so the rejection is traceable.
    response = await client.post(
        "/auth/register",
        json={"email": "x@x.com", "password": "abcdefghij"},
    )
    assert response.status_code == 403
    assert "X-Request-ID" in response.headers
    assert len(response.headers["X-Request-ID"]) > 0


@pytest.mark.asyncio
async def test_get_sets_csrf_cookie(client):
    response = await client.get("/health")
    assert "clinlit_csrf" in response.cookies
    assert len(response.cookies["clinlit_csrf"]) > 0


@pytest.mark.asyncio
async def test_post_with_matching_csrf_passes_middleware(client):
    bootstrap = await client.get("/health")
    csrf = bootstrap.cookies["clinlit_csrf"]
    client.headers["X-CSRF-Token"] = csrf
    client.cookies.set("clinlit_csrf", csrf)

    # The endpoint downstream needs a DB which isn't set up in this fixture,
    # so it will raise after passing CSRF. The point is to confirm CSRF lets
    # the request through; a raised RuntimeError from the handler proves that.
    try:
        response = await client.post(
            "/auth/register",
            json={"email": "y@y.com", "password": "abcdefghij"},
        )
    except RuntimeError as exc:
        assert "DB not initialized" in str(exc)
        return

    assert not (
        response.status_code == 403
        and response.json().get("detail") == "CSRF token missing or invalid"
    )
