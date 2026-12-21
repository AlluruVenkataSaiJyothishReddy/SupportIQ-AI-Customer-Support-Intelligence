from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.ai import limited
from app.api.deps import DbSession, Gate, require_any
from app.core.permissions import Permission
from app.models import SecurityEvent, User
from app.schemas.security import ScanRequest, SecurityEventOut
from app.security.gate import SecurityState
from app.services.security import scan_and_record

router = APIRouter(prefix="/api/v1/security", tags=["security"])


@router.post("/scan", response_model=SecurityEventOut)
def scan(
    body: ScanRequest,
    db: DbSession,
    gate: Gate,
    user: Annotated[User, Depends(limited(Permission.SECURITY_SCAN))],
) -> SecurityEvent:
    """Check text for prompt injection. Only `safe` would let AI propose a sensitive action."""
    return scan_and_record(db, gate, body.text, source="manual", actor_id=user.id)


@router.get(
    "/events",
    response_model=list[SecurityEventOut],
    dependencies=[Depends(require_any(Permission.AUDIT_READ))],
)
def list_events(
    db: DbSession,
    state: SecurityState | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SecurityEvent]:
    query = select(SecurityEvent).order_by(SecurityEvent.created_at.desc(), SecurityEvent.id)
    if state:
        query = query.where(SecurityEvent.state == state.value)
    return list(db.scalars(query.limit(limit).offset(offset)))
