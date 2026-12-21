from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.deps import DbSession, require_any
from app.core.permissions import Permission
from app.models import AuditLog, User
from app.schemas.approvals import AuditOut
from app.schemas.text import StorableText

router = APIRouter(prefix="/api/v1/audit-logs", tags=["audit"])


@router.get(
    "",
    dependencies=[Depends(require_any(Permission.AUDIT_READ))],
)
def list_audit_logs(
    db: DbSession,
    event: StorableText | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before_id: int | None = None,
) -> list[AuditOut]:
    query = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if event:
        query = query.where(AuditLog.event == event)
    if before_id:
        query = query.where(AuditLog.id < before_id)
    entries = list(db.scalars(query))
    actors = {e.actor_id for e in entries if e.actor_id}
    names = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(actors))).all())
    found = [AuditOut.model_validate(e) for e in entries]
    for entry in found:
        entry.actor_name = names.get(entry.actor_id)
    return found
