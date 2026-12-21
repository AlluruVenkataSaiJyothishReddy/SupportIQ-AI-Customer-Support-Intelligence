"""Human approval of sensitive actions, and their execution.

1. The action and its arguments come from the signed database row, never from the reviewer.
2. A decision happens once, under a row lock, before the approval expires.
3. The operation is recorded before the provider is called, so a crash leaves a visible
   PENDING operation instead of a silent gap or a second attempt.
"""

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy import ColumnElement, Numeric, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import OperationsMode, Settings
from app.core.errors import (
    Conflict,
    Expired,
    InvalidAction,
    NotFound,
    PermissionDenied,
    SecurityBlocked,
)
from app.core.permissions import Permission
from app.core.security import sign_payload, signatures_match, utcnow
from app.integrations.base import OperationRejected, OperationResult, OperationsAdapter, Order
from app.models import (
    ActionType,
    ApprovalRequest,
    ApprovalStatus,
    BusinessOperation,
    OperationStatus,
    SecurityEvent,
    Ticket,
    User,
)
from app.schemas.actions import CancelOrderAction, RefundAction, sensitive_action_adapter
from app.schemas.approvals import ApprovalFigures, RefundTotal
from app.services import audit
from app.services.operations import fetch_order

logger = logging.getLogger(__name__)

_TARGET = "approval_request"
_DECIDE_PERMISSION = {
    ActionType.REFUND: Permission.DECIDE_REFUND,
    ActionType.CANCEL_ORDER: Permission.DECIDE_CANCEL_ORDER,
}


def _signature(approval: ApprovalRequest, settings: Settings) -> str:
    return sign_payload(
        {
            "id": str(approval.id),
            "ticket_id": str(approval.ticket_id),
            "action": approval.action,
            "mode": approval.mode,
            "order_reference": approval.order_reference,
            "arguments": approval.arguments,
            "requested_by_id": str(approval.requested_by_id),
            "expires_at": int(approval.expires_at.timestamp()),
            "security_event_id": str(approval.security_event_id or ""),
        },
        settings,
    )


def _order_problem(
    order: Order | None, action: RefundAction | CancelOrderAction
) -> tuple[str, str] | None:
    """An early check for a clear message. The provider enforces the same rules when it runs."""
    if order is None:
        return "order_not_found", "No matching order was found for this ticket's customer"
    if isinstance(action, CancelOrderAction):
        return None if order.can_cancel else ("not_cancellable", "This order cannot be cancelled")
    if action.currency != order.currency:
        return "wrong_currency", f"This order was paid in {order.currency}"
    if action.amount > order.refundable:
        return "amount_over_refundable", "The amount is more than can be refunded on this order"
    return None


def create_request(
    db: Session,
    requester: User,
    ticket_id: uuid.UUID,
    action: RefundAction | CancelOrderAction,
    adapter: OperationsAdapter,
    settings: Settings,
    security_event_id: uuid.UUID | None = None,
) -> ApprovalRequest:
    """`security_event_id` marks an AI proposal; only services.ai_actions may pass it."""
    actor_id = requester.id

    def deny(reason: str) -> None:
        audit.record_denied(
            db,
            "approval.request",
            actor_id=actor_id,
            target_type="ticket",
            target_id=ticket_id,
            reason=reason,
            action=action.action.value,
        )

    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        deny("ticket_not_found")
        raise NotFound("Ticket not found")
    if ticket.order_reference != action.order_reference:
        deny("order_not_on_ticket")
        raise InvalidAction("This order does not belong to the ticket")
    if isinstance(action, RefundAction) and action.amount > settings.max_refund_amount:
        deny("amount_over_maximum")
        raise InvalidAction("Refund amount is above the maximum allowed")
    if ticket.is_demo and adapter.mode is OperationsMode.PRODUCTION:
        deny("demo_ticket_in_production")
        raise InvalidAction("Demo tickets cannot be used with real operations")

    order = fetch_order(db, ticket, adapter)
    problem = _order_problem(order, action)
    if problem:
        code, message = problem
        deny(code)
        raise InvalidAction(message)

    same_action = (
        ApprovalRequest.mode == adapter.mode.value,
        ApprovalRequest.action == action.action.value,
        ApprovalRequest.order_reference == action.order_reference,
    )
    # A lapsed request must not block a new one.
    db.execute(
        update(ApprovalRequest)
        .where(
            *same_action,
            ApprovalRequest.status == ApprovalStatus.PENDING,
            ApprovalRequest.expires_at <= utcnow(),
        )
        .values(status=ApprovalStatus.EXPIRED.value)
    )
    already_run = db.scalar(
        select(BusinessOperation.id).where(
            BusinessOperation.mode == adapter.mode.value,
            BusinessOperation.action == action.action.value,
            BusinessOperation.order_reference == action.order_reference,
            BusinessOperation.status != OperationStatus.FAILED,
        )
    )
    if already_run:
        deny("already_executed")
        raise Conflict("This action has already been carried out or is in progress for the order")

    approval = ApprovalRequest(
        id=uuid.uuid4(),
        ticket_id=ticket.id,
        action=action.action.value,
        mode=adapter.mode.value,
        order_reference=action.order_reference,
        arguments=action.model_dump(mode="json"),
        requested_by_id=actor_id,
        security_event_id=security_event_id,
        # Whole seconds, so the signed value survives the database round trip exactly.
        expires_at=(utcnow() + timedelta(minutes=settings.approval_ttl_minutes)).replace(
            microsecond=0
        ),
    )
    approval.signature = _signature(approval, settings)
    db.add(approval)
    try:
        db.flush()
    except IntegrityError as exc:
        # The partial unique index settles races between simultaneous requests.
        deny("duplicate_pending")
        raise Conflict("The same action is already awaiting approval for this order") from exc

    audit.record(
        db,
        "approval.request",
        "success",
        actor_id=actor_id,
        target_type=_TARGET,
        target_id=approval.id,
        arguments=approval.arguments,
        proposed_by_ai=approval.proposed_by_ai,
    )
    db.commit()
    return approval


def _authorise_reviewer(
    reviewer: User,
    approval: ApprovalRequest,
    action: RefundAction | CancelOrderAction,
    settings: Settings,
) -> str | None:
    """Return why the reviewer may not decide this request, or None if they may."""
    if approval.requested_by_id == reviewer.id:
        return "self_review"
    if _DECIDE_PERMISSION[action.action] not in reviewer.permissions:
        return "missing_action_permission"
    if (
        isinstance(action, RefundAction)
        and action.amount > settings.reviewer_refund_limit
        and Permission.DECIDE_REFUND_UNLIMITED not in reviewer.permissions
    ):
        return "amount_over_reviewer_limit"
    return None


_DENIAL_MESSAGES = {
    "self_review": "You cannot decide your own request",
    "missing_action_permission": "Your role cannot decide this type of action",
    "amount_over_reviewer_limit": "This refund is above your limit and needs a manager",
}


def why_not_decide(
    user: User, approval: ApprovalRequest, adapter: OperationsAdapter, settings: Settings
) -> str | None:
    """For display only: `decide` makes the real checks again."""
    if approval.status != ApprovalStatus.PENDING:
        return f"This request is {approval.status}"
    if approval.mode != adapter.mode.value:
        return f"This was requested in {approval.mode} mode, which is not active now"
    try:
        action = sensitive_action_adapter.validate_python(approval.arguments)
    except ValidationError:
        return "This request is not valid"
    refusal = _authorise_reviewer(user, approval, action, settings)
    return _DENIAL_MESSAGES[refusal] if refusal else None


def decide(
    db: Session,
    reviewer: User,
    approval_id: uuid.UUID,
    decision: Literal["approve", "reject"],
    note: str | None,
    adapter: OperationsAdapter,
    settings: Settings,
) -> ApprovalRequest:
    reviewer_id = reviewer.id

    def deny(reason: str, **detail: Any) -> None:
        audit.record_denied(
            db,
            "approval.decide",
            actor_id=reviewer_id,
            target_type=_TARGET,
            target_id=approval_id,
            reason=reason,
            decision=decision,
            **detail,
        )

    # Lock the row: a concurrent decision waits here, then sees the updated status.
    approval = db.scalar(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id).with_for_update()
    )
    if approval is None:
        deny("not_found")
        raise NotFound("Approval request not found")

    # Integrity first: nothing on a tampered row can be trusted, including its expiry.
    try:
        action = sensitive_action_adapter.validate_python(approval.arguments)
    except ValidationError:
        action = None
    if (
        action is None
        or action.action.value != approval.action
        or action.order_reference != approval.order_reference
        or not signatures_match(approval.signature, _signature(approval, settings))
    ):
        logger.error("Approval %s failed its integrity check", approval_id)
        deny("integrity_check_failed")
        raise Conflict("This request failed its integrity check and cannot be decided")

    if approval.mode != adapter.mode.value:
        mode = approval.mode
        deny("mode_changed", requested_in=mode, active=adapter.mode.value)
        raise Conflict(f"This was requested in {mode} mode, which is not active now")

    if approval.security_event_id is not None:
        event = db.get(SecurityEvent, approval.security_event_id)
        if event is None or event.state != "safe" or event.ticket_id != approval.ticket_id:
            deny("security_check_not_safe")
            raise SecurityBlocked("The security check for this AI proposal did not pass")

    refusal = _authorise_reviewer(reviewer, approval, action, settings)
    if refusal:
        deny(refusal)
        raise PermissionDenied(_DENIAL_MESSAGES[refusal])

    if approval.status != ApprovalStatus.PENDING:
        status = approval.status
        deny("not_pending", status=status)
        if status == ApprovalStatus.EXPIRED:
            raise Expired("This request has expired")
        raise Conflict(f"This request was already {status}")

    now = utcnow()
    if approval.expires_at <= now:
        approval.status = ApprovalStatus.EXPIRED.value
        audit.record(
            db,
            "approval.decide",
            "denied",
            actor_id=reviewer_id,
            target_type=_TARGET,
            target_id=approval_id,
            reason="expired",
            decision=decision,
        )
        db.commit()
        raise Expired("This request has expired")

    approval.reviewer_id = reviewer_id
    approval.decided_at = now
    approval.decision_note = note
    approval.status = (
        ApprovalStatus.APPROVED if decision == "approve" else ApprovalStatus.REJECTED
    ).value
    operation = None
    if decision == "approve":
        operation = BusinessOperation(
            approval=approval,
            action=approval.action,
            order_reference=approval.order_reference,
            mode=adapter.mode.value,
            status=OperationStatus.PENDING.value,
        )
        db.add(operation)
        try:
            db.flush()
        except IntegrityError as exc:
            deny("already_executed")
            raise Conflict("This action has already been carried out for the order") from exc
    audit.record(
        db,
        "approval.decide",
        "success",
        actor_id=reviewer_id,
        target_type=_TARGET,
        target_id=approval_id,
        decision=decision,
        arguments=approval.arguments,
    )
    db.commit()  # The decision is durable, and the lock released, before calling the provider.

    if operation is not None:
        _execute(db, operation, action, adapter, reviewer_id)
    return approval


def _execute(
    db: Session,
    operation: BusinessOperation,
    action: RefundAction | CancelOrderAction,
    adapter: OperationsAdapter,
    reviewer_id: uuid.UUID,
) -> None:
    try:
        result = adapter.execute(
            action.action, action.model_dump(mode="json"), str(operation.approval_id)
        )
    except OperationRejected as exc:
        result = OperationResult(OperationStatus.FAILED, f"Rejected by the provider: {exc}")
    except Exception:
        logger.exception("Operation %s ended without a clear outcome", operation.id)
        result = OperationResult(
            OperationStatus.UNKNOWN,
            "No clear answer from the provider. It may have gone through; check before retrying.",
        )
    if (result.status is OperationStatus.SIMULATED) != (
        adapter.mode is OperationsMode.DEMO
    ) and result.status in (OperationStatus.SIMULATED, OperationStatus.CONFIRMED):
        logger.error("Adapter %s returned an impossible status", adapter.mode)
        result = OperationResult(
            OperationStatus.UNKNOWN, "The integration returned a status not valid for its mode."
        )

    operation.status = result.status.value
    operation.detail = result.detail
    operation.provider_reference = result.provider_reference
    if result.status in (
        OperationStatus.SIMULATED,
        OperationStatus.CONFIRMED,
        OperationStatus.FAILED,
    ):
        operation.completed_at = utcnow()
    audit.record(
        db,
        "operation.execute",
        result.status.value,
        actor_id=reviewer_id,
        target_type="business_operation",
        target_id=operation.id,
        mode=operation.mode,
        action=operation.action,
        provider_reference=result.provider_reference,
    )
    db.commit()


def list_requests(
    db: Session,
    user: User,
    status: ApprovalStatus | None,
    limit: int,
    offset: int,
    ticket_id: uuid.UUID | None = None,
    is_demo: bool | None = None,
) -> list[ApprovalRequest]:
    expire_overdue(db)
    query = (
        select(ApprovalRequest)
        .options(
            joinedload(ApprovalRequest.ticket).joinedload(Ticket.customer),
            joinedload(ApprovalRequest.operation),
        )
        .order_by(ApprovalRequest.created_at.desc())
    )
    if ticket_id:
        query = query.where(ApprovalRequest.ticket_id == ticket_id)
    if is_demo is not None:
        query = query.join(ApprovalRequest.ticket).where(Ticket.is_demo == is_demo)
    if Permission.APPROVALS_READ_ALL not in user.permissions:
        query = query.where(ApprovalRequest.requested_by_id == user.id)
    if status:
        query = query.where(ApprovalRequest.status == status)
    return list(db.scalars(query.limit(limit).offset(offset)))


def get_request(db: Session, user: User, approval_id: uuid.UUID) -> ApprovalRequest:
    expire_overdue(db)
    approval = db.get(ApprovalRequest, approval_id)
    # Someone else's request looks the same as a missing one.
    if approval is None or (
        approval.requested_by_id != user.id
        and Permission.APPROVALS_READ_ALL not in user.permissions
    ):
        raise NotFound("Approval request not found")
    return approval


def figures(
    db: Session,
    user: User,
    is_demo: bool,
    start: datetime,
    adapter: OperationsAdapter,
    settings: Settings,
) -> ApprovalFigures:
    """What waits now, and what became of requests made since `start`. People who may only read
    their own requests get figures about those alone."""
    expire_overdue(db)
    visible: list[ColumnElement[bool]] = [Ticket.is_demo == is_demo]
    if Permission.APPROVALS_READ_ALL not in user.permissions:
        visible.append(ApprovalRequest.requested_by_id == user.id)

    def base(*columns):
        return (
            select(*columns)
            .select_from(ApprovalRequest)
            .join(ApprovalRequest.ticket)
            .outerjoin(ApprovalRequest.operation)
            .where(*visible)
        )

    waiting = list(
        db.scalars(base(ApprovalRequest).where(ApprovalRequest.status == ApprovalStatus.PENDING))
    )
    unsettled = db.scalar(
        base(func.count()).where(
            BusinessOperation.status.in_([OperationStatus.UNKNOWN, OperationStatus.PENDING])
        )
    )
    recent = ApprovalRequest.created_at >= start
    total = func.count()
    wait = ApprovalRequest.decided_at - ApprovalRequest.created_at
    requested, by_ai, approved, rejected, expired, median = db.execute(
        base(
            total,
            func.count(ApprovalRequest.security_event_id),
            total.filter(ApprovalRequest.status == ApprovalStatus.APPROVED),
            total.filter(ApprovalRequest.status == ApprovalStatus.REJECTED),
            total.filter(ApprovalRequest.status == ApprovalStatus.EXPIRED),
            func.percentile_cont(0.5).within_group(wait),
        ).where(recent)
    ).one()

    # Only refunds the provider answered for. Money that may have moved is never counted as moved.
    amount = ApprovalRequest.arguments["amount"].astext.cast(Numeric(14, 2))
    currency = ApprovalRequest.arguments["currency"].astext
    refunds = db.execute(
        base(BusinessOperation.mode, currency, total, func.sum(amount))
        .where(
            recent,
            BusinessOperation.action == ActionType.REFUND,
            BusinessOperation.status.in_([OperationStatus.SIMULATED, OperationStatus.CONFIRMED]),
        )
        .group_by(BusinessOperation.mode, currency)
        .order_by(BusinessOperation.mode, currency)
    )
    return ApprovalFigures(
        waiting=len(waiting),
        waiting_for_you=sum(why_not_decide(user, a, adapter, settings) is None for a in waiting),
        unsettled=unsettled or 0,
        requested=requested,
        requested_by_ai=by_ai,
        approved=approved,
        rejected=rejected,
        expired=expired,
        median_decision_minutes=(
            round(median.total_seconds() / 60, 2) if median is not None else None
        ),
        refunds=[
            RefundTotal(mode=mode, currency=code, count=n, amount=paid)
            for mode, code, n, paid in refunds
        ],
    )


def expire_overdue(db: Session) -> None:
    db.execute(
        update(ApprovalRequest)
        .where(
            ApprovalRequest.status == ApprovalStatus.PENDING,
            ApprovalRequest.expires_at <= utcnow(),
        )
        .values(status=ApprovalStatus.EXPIRED.value)
    )
    db.commit()
