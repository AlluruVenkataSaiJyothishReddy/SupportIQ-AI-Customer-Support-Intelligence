import uuid

from sqlalchemy.orm import Session

from app.models import SecurityEvent
from app.security.gate import SecurityGate
from app.services.audit import request_id_var


def scan_and_record(
    db: Session,
    gate: SecurityGate,
    text: str,
    *,
    source: str,
    actor_id: uuid.UUID | None,
    ticket_id: uuid.UUID | None = None,
) -> SecurityEvent:
    """Scan text and log the result. If the result cannot be logged this raises, so the caller
    never proceeds on an unrecorded scan."""
    db.commit()  # Hand back the database connection while waiting for the AI provider.
    result = gate.scan(text)
    event = SecurityEvent(
        state=result.state.value,
        reason=result.reason,
        rules=result.rules,
        source=source,
        text_length=len(text),
        actor_id=actor_id,
        ticket_id=ticket_id,
        request_id=request_id_var.get(),
    )
    db.add(event)
    db.commit()
    return event
