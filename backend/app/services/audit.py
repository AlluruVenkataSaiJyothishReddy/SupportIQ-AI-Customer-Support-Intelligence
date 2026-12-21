import uuid
from contextvars import ContextVar
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def record(
    db: Session,
    event: str,
    outcome: str,
    *,
    actor_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: object | None = None,
    **detail: Any,
) -> None:
    """Add an audit row to the current transaction, so it commits or rolls back with the work."""
    db.add(
        AuditLog(
            event=event,
            outcome=outcome,
            actor_id=actor_id,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            request_id=request_id_var.get(),
            detail=detail,
        )
    )


def record_denied(db: Session, event: str, **kwargs: Any) -> None:
    """Discard the refused work, then commit the denial so it survives the error response."""
    db.rollback()
    record(db, event, "denied", **kwargs)
    db.commit()
