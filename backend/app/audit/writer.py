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
