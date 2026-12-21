"""Order lookups, and settling operations whose outcome was unclear."""

import uuid
from datetime import timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import OperationsMode, Settings
from app.core.errors import Conflict, NotFound, PermissionDenied, ServiceUnavailable
from app.core.security import utcnow
from app.integrations.base import OperationsAdapter, Order, ProviderUnavailable
from app.models import BusinessOperation, OperationStatus, Ticket, User
from app.services import audit

_EVENT = "operation.resolve"


def fetch_order(db: Session, ticket: Ticket, adapter: OperationsAdapter) -> Order | None:
    """The ticket's order, or None if it does not exist or belongs to another customer."""
    if ticket.order_reference is None:
        return None
    email = ticket.customer.email
    db.commit()  # Hand back the database connection while waiting for the provider.
    try:
        order = adapter.get_order(ticket.order_reference)
    except ProviderUnavailable as exc:
        raise ServiceUnavailable("The order system is not available. Try again later.") from exc
    if order is None or order.customer_email.lower() != email.lower():
        return None
    return order


def get_ticket_order(db: Session, ticket_id: uuid.UUID, adapter: OperationsAdapter) -> Order:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise NotFound("Ticket not found")
    order = fetch_order(db, ticket, adapter)
    if order is None:
        raise NotFound("No matching order was found for this ticket")
    return order


def list_operations(
    db: Session, status: OperationStatus | None, limit: int, offset: int
) -> list[BusinessOperation]:
    query = select(BusinessOperation).order_by(BusinessOperation.created_at.desc())
    if status:
        query = query.where(BusinessOperation.status == status.value)
    return list(db.scalars(query.limit(limit).offset(offset)))


def _is_stale(operation: BusinessOperation, settings: Settings) -> bool:
    """Old enough that the original request cannot still be on its way."""
    return operation.created_at <= utcnow() - timedelta(minutes=settings.operation_stale_minutes)


def _load_unsettled(
    db: Session, operation_id: uuid.UUID, settings: Settings, *, lock: bool
) -> BusinessOperation:
    query = select(BusinessOperation).where(BusinessOperation.id == operation_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    operation = db.scalar(query)
    if operation is None:
        raise NotFound("Operation not found")
    if operation.status == OperationStatus.PENDING and not _is_stale(operation, settings):
        raise Conflict("This operation may still be running. Try again in a few minutes.")
    if operation.status not in (OperationStatus.PENDING, OperationStatus.UNKNOWN):
        raise Conflict(f"This operation is already settled as {operation.status}")
    return operation


def _settle(
    db: Session,
    operation: BusinessOperation,
    status: OperationStatus,
    detail: str,
    user_id: uuid.UUID,
    method: str,
) -> BusinessOperation:
    operation.status = status.value
    operation.detail = detail
    operation.completed_at = utcnow()
    operation.resolved_by_id = user_id
    audit.record(
        db,
        _EVENT,
        status.value,
        actor_id=user_id,
        target_type="business_operation",
        target_id=operation.id,
        method=method,
        detail=detail,
    )
    db.commit()
    return operation


def check_with_provider(
    db: Session,
    user: User,
    operation_id: uuid.UUID,
    adapter: OperationsAdapter,
    settings: Settings,
) -> BusinessOperation:
    """Ask the provider what happened. Never repeats the operation."""
    user_id = user.id
    operation = _load_unsettled(db, operation_id, settings, lock=False)
    if operation.mode != adapter.mode.value:
        raise Conflict(f"This operation ran in {operation.mode} mode, which is not active now")
    key = str(operation.approval_id)
    db.commit()
    try:
        found = adapter.find_operation(key)
    except ProviderUnavailable as exc:
        raise ServiceUnavailable("The provider is not available. Try again later.") from exc

    operation = _load_unsettled(db, operation_id, settings, lock=True)
    if found is None:
        if not _is_stale(operation, settings):
            raise Conflict("The provider has no record of it yet. Try again in a few minutes.")
        status, detail = OperationStatus.FAILED, "The provider never received this operation."
    elif found.status in (OperationStatus.CONFIRMED, OperationStatus.FAILED):
        status, detail = found.status, found.detail
        operation.provider_reference = found.provider_reference
    else:
        raise Conflict("The provider has not finished processing it. Try again later.")
    return _settle(db, operation, status, detail, user_id, "provider_lookup")


def resolve_manually(
    db: Session,
    user: User,
    operation_id: uuid.UUID,
    outcome: Literal["confirmed", "failed"],
    evidence: str,
    settings: Settings,
) -> BusinessOperation:
    """Record what a person established outside SupportIQ, such as on the provider's dashboard."""
    user_id = user.id
    operation = _load_unsettled(db, operation_id, settings, lock=True)
    approval = operation.approval
    # Marking it failed allows a second refund, so it needs someone not already involved.
    if user_id in (approval.reviewer_id, approval.requested_by_id):
        audit.record_denied(
            db,
            _EVENT,
            actor_id=user_id,
            target_type="business_operation",
            target_id=operation_id,
            reason="involved_in_approval",
        )
        raise PermissionDenied("Someone who did not request or approve this must resolve it")
    if operation.mode == OperationsMode.DEMO and outcome == "confirmed":
        raise Conflict("A demo operation can never be confirmed, because nothing really happened")
    return _settle(
        db,
        operation,
        OperationStatus(outcome),
        f"Resolved by a person. Evidence: {evidence}",
        user_id,
        "manual",
    )
