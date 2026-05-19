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
