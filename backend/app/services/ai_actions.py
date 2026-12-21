"""The only way for AI output to become a sensitive action: as a proposal a person must approve.

No endpoint calls this yet; the AI agent in Phase 8 will.
"""

import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import InvalidAction, NotFound, PermissionDenied, SecurityBlocked
from app.core.permissions import Permission
from app.integrations.base import OperationsAdapter
from app.models import ApprovalRequest, Ticket, User
from app.schemas.actions import sensitive_action_adapter
from app.security.gate import SecurityGate, SecurityState
from app.services import approvals, audit
from app.services.security import scan_and_record


def propose(
    db: Session,
    gate: SecurityGate,
    *,
    on_behalf_of: User,
    ticket_id: uuid.UUID,
    source_text: str,
    model_output: Any,
    adapter: OperationsAdapter,
    settings: Settings,
) -> ApprovalRequest:
    """Turn untrusted model output into a pending approval request.

    `source_text` must be everything untrusted the model read. It is scanned here rather than
    accepting a caller's claim that it was. The person's own permissions apply; nothing in
    `model_output` can add to them.
    """
    actor_id = on_behalf_of.id

    def deny(reason: str) -> None:
        audit.record_denied(
            db,
            "ai.propose_action",
            actor_id=actor_id,
            target_type="ticket",
            target_id=ticket_id,
            reason=reason,
        )

    if Permission.APPROVALS_REQUEST not in on_behalf_of.permissions:
        deny("missing_permission")
        raise PermissionDenied("You do not have permission to do this")
    if db.get(Ticket, ticket_id) is None:
        deny("ticket_not_found")
        raise NotFound("Ticket not found")

    event = scan_and_record(
        db, gate, source_text, source="ai_action", actor_id=actor_id, ticket_id=ticket_id
    )
    if event.state != SecurityState.SAFE:
        deny(f"security_{event.state}")
        raise SecurityBlocked(
            "AI cannot act on this message. A person can still handle the ticket."
        )
    try:
        action = sensitive_action_adapter.validate_python(model_output)
    except ValidationError as exc:
        deny("invalid_model_output")
        raise InvalidAction("The AI proposed an action that is not allowed") from exc
    return approvals.create_request(
        db, on_behalf_of, ticket_id, action, adapter, settings, security_event_id=event.id
    )
