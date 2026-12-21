import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin, one_of
from app.models.ticket import Ticket
from app.models.user import User


class ActionType(StrEnum):
    REFUND = "refund"
    CANCEL_ORDER = "cancel_order"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class OperationStatus(StrEnum):
    PENDING = "pending"  # recorded, outcome not yet known
    SIMULATED = "simulated"  # demo only: nothing happened in the real world
    CONFIRMED = "confirmed"  # the provider confirmed it
    FAILED = "failed"  # the provider definitely did not do it
    UNKNOWN = "unknown"  # it may have happened; a person must reconcile


_MODE_VALID = "mode IN ('demo', 'sandbox', 'production')"


class ApprovalRequest(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        one_of("action", ActionType),
        one_of("status", ApprovalStatus),
        CheckConstraint(_MODE_VALID, name="mode_valid"),
        CheckConstraint(
            "reviewer_id IS NULL OR reviewer_id <> requested_by_id", name="no_self_review"
        ),
        CheckConstraint(
            "status NOT IN ('approved', 'rejected') "
            "OR (reviewer_id IS NOT NULL AND decided_at IS NOT NULL)",
            name="decision_has_reviewer",
        ),
        # At most one open request per action and order, even under concurrent submissions.
        Index(
            "uq_approval_requests_open",
            "mode",
            "action",
            "order_reference",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_approval_requests_status_expires_at", "status", "expires_at"),
    )

    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id"), index=True)
    action: Mapped[str] = mapped_column(String(40))
    order_reference: Mapped[str] = mapped_column(String(40))
    arguments: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The environment it was requested in. It can only ever be executed there.
    mode: Mapped[str] = mapped_column(String(20))
    signature: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default=ApprovalStatus.PENDING.value)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    requested_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    # Set only when AI proposed the action: the scan that allowed it.
    security_event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("security_events.id"))
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)

    ticket: Mapped[Ticket] = relationship()
    requested_by: Mapped[User] = relationship(foreign_keys=[requested_by_id])
    reviewer: Mapped[User | None] = relationship(foreign_keys=[reviewer_id])
    operation: Mapped["BusinessOperation | None"] = relationship(back_populates="approval")

    @property
    def ticket_reference(self) -> str:
        return self.ticket.reference

    @property
    def ticket_subject(self) -> str:
        return self.ticket.subject

    @property
    def customer_name(self) -> str:
        return self.ticket.customer.name

    @property
    def is_demo(self) -> bool:
        return self.ticket.is_demo

    @property
    def requested_by_name(self) -> str:
        return self.requested_by.full_name

    @property
    def reviewer_name(self) -> str | None:
        return self.reviewer.full_name if self.reviewer else None

    @property
    def proposed_by_ai(self) -> bool:
        return self.security_event_id is not None


class BusinessOperation(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "business_operations"
    __table_args__ = (
        one_of("action", ActionType),
        one_of("status", OperationStatus),
        CheckConstraint(_MODE_VALID, name="mode_valid"),
        # The database itself refuses a demo result recorded as real, and the reverse.
        CheckConstraint("status <> 'confirmed' OR mode <> 'demo'", name="demo_never_confirmed"),
        CheckConstraint("status <> 'simulated' OR mode = 'demo'", name="simulated_only_in_demo"),
        # An action runs once per order unless the earlier attempt definitely failed.
        Index(
            "uq_business_operations_live",
            "mode",
            "action",
            "order_reference",
            unique=True,
            postgresql_where=text("status <> 'failed'"),
        ),
    )

    # Unique: one approval can never produce two executions. Also the provider idempotency key.
    approval_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("approval_requests.id"), unique=True)
    action: Mapped[str] = mapped_column(String(40))
    order_reference: Mapped[str] = mapped_column(String(40))
    mode: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default=OperationStatus.PENDING.value)
    provider_reference: Mapped[str | None] = mapped_column(String(200))
    detail: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when the first outcome was unclear and someone settled it later.
    resolved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    approval: Mapped[ApprovalRequest] = relationship(back_populates="operation")
