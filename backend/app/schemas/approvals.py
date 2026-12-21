import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.actions import SensitiveAction
from app.schemas.text import StorableText


class ApprovalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: uuid.UUID
    request: SensitiveAction


class ApprovalDecision(BaseModel):
    """A decision only. Extra fields are refused, so a reviewer cannot alter the action."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    note: StorableText | None = Field(default=None, max_length=1000)


class OperationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    mode: str
    status: str
    provider_reference: str | None
    detail: str | None
    completed_at: datetime | None


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_id: uuid.UUID
    action: str
    mode: str
    arguments: dict[str, Any]
    status: str
    created_at: datetime
    expires_at: datetime
    requested_by_id: uuid.UUID
    proposed_by_ai: bool
    reviewer_id: uuid.UUID | None
    decided_at: datetime | None
    decision_note: str | None
    operation: OperationOut | None

    ticket_reference: str
    ticket_subject: str
    customer_name: str
    is_demo: bool  # whether the ticket is invented; `mode` says the same about the operation
    requested_by_name: str
    reviewer_name: str | None
    # Why the signed-in user may not decide this, or None if they may.
    cannot_decide: str | None = None


class RefundTotal(BaseModel):
    mode: str  # demo refunds are simulated, and are never added to real ones
    currency: str
    count: int
    amount: Decimal


class ApprovalFigures(BaseModel):
    # Right now, whatever the period.
    waiting: int
    waiting_for_you: int
    unsettled: int  # approved, but nobody knows yet whether the provider did it
    # Requests made in the period.
    requested: int
    requested_by_ai: int
    approved: int
    rejected: int
    expired: int
    median_decision_minutes: float | None
    refunds: list[RefundTotal]


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    occurred_at: datetime
    actor_id: uuid.UUID | None
    actor_name: str | None = None
    event: str
    outcome: str
    target_type: str | None
    target_id: str | None
    request_id: str | None
    detail: dict[str, Any]
