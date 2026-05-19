import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.audit.models import AuditEvent, AuditSource
from app.audit.writer import record
from app.auth.models import User  # noqa: F401 — register table so FK target exists
from app.core.db import Base


@pytest.fixture
async def session(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "x")
    monkeypatch.setenv("POSTGRES_DB", "x")
    monkeypatch.setenv("POSTGRES_USER", "x")
    monkeypatch.setenv("POSTGRES_PASSWORD", "x" * 8)
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("CSRF_SECRET", "b" * 32)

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

    fetched = (
        await session.execute(select(AuditEvent).where(AuditEvent.id == event.id))
    ).scalar_one()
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
