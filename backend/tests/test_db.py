import pytest
from sqlalchemy import text

from app.core.db import Base, get_engine, get_session_factory


@pytest.mark.asyncio
async def test_engine_executes_select_one(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "x")
    monkeypatch.setenv("POSTGRES_DB", "x")
    monkeypatch.setenv("POSTGRES_USER", "x")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x" * 8)
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

    engine = get_engine("sqlite+aiosqlite:///:memory:")
    session_factory = get_session_factory(engine)

    async with session_factory() as session:
        result = await session.execute(text("SELECT 1"))
        assert result.scalar_one() == 1

    await engine.dispose()


def test_base_is_declarative():
    from sqlalchemy.orm import DeclarativeBase
    assert issubclass(Base, DeclarativeBase)
