import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin, one_of
from app.models.user import User


class TicketCategory(StrEnum):
    BILLING = "billing"
    TECHNICAL = "technical"
    FEATURE_REQUEST = "feature_request"
    ACCOUNT = "account"
    OTHER = "other"


class TicketPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class TicketStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    WAITING_ON_CUSTOMER = "waiting_on_customer"
    ESCALATED = "escalated"
    RESOLVED = "resolved"


class Sentiment(StrEnum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


class Channel(StrEnum):
    WEB = "web"
    EMAIL = "email"
    CHAT = "chat"
    VOICE = "voice"


class AIInvolvement(StrEnum):
    NONE = "none"
    ASSISTED = "assisted"  # AI drafted or classified; a person handled it
    HANDLED = "handled"  # AI handled the conversation


class ResolvedBy(StrEnum):
    AI = "ai"
    HUMAN = "human"


class ActorKind(StrEnum):
    USER = "user"
    AI = "ai"
    SYSTEM = "system"


class Customer(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "customers"
    # Lets tickets and conversations reference (id, is_demo) together.
    __table_args__ = (UniqueConstraint("id", "is_demo", name="uq_customers_id_is_demo"),)

    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    company: Mapped[str | None] = mapped_column(String(200))
    is_demo: Mapped[bool] = mapped_column(default=False)


class Ticket(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "tickets"
    __table_args__ = (
        # Demo and real data can never mix: a ticket always matches its customer.
        ForeignKeyConstraint(
            ["customer_id", "is_demo"],
            ["customers.id", "customers.is_demo"],
            name="fk_tickets_customer_id_is_demo_customers",
            onupdate="CASCADE",
        ),
        UniqueConstraint("id", "customer_id", name="uq_tickets_id_customer_id"),
        one_of("category", TicketCategory),
        one_of("priority", TicketPriority),
        one_of("status", TicketStatus),
        one_of("sentiment", Sentiment),
        one_of("channel", Channel),
        one_of("ai_involvement", AIInvolvement),
        one_of("resolved_by", ResolvedBy),
        CheckConstraint(
            "(status = 'resolved') = (resolved_at IS NOT NULL) "
            "AND (resolved_at IS NULL) = (resolved_by IS NULL)",
            name="resolution_complete",
        ),
        CheckConstraint(
            "resolved_by IS DISTINCT FROM 'ai' OR ai_involvement = 'handled'",
            name="ai_resolution_is_ai_handled",
        ),
        CheckConstraint(
            "first_response_at >= created_at AND resolved_at >= created_at", name="times_in_order"
        ),
        CheckConstraint(
            "csat_score IS NULL OR (csat_score BETWEEN 1 AND 5 AND resolved_at IS NOT NULL)",
            name="csat_after_resolution",
        ),
        Index("ix_tickets_status_priority_created_at", "status", "priority", "created_at"),
        Index("ix_tickets_created_at", "created_at"),
    )

    number: Mapped[int] = mapped_column(Integer, Identity(always=True, start=1001), unique=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(index=True)
    subject: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    # The only order that sensitive actions on this ticket may touch.
    order_reference: Mapped[str | None] = mapped_column(String(40))
    is_demo: Mapped[bool] = mapped_column(default=False)

    category: Mapped[str] = mapped_column(String(40), default=TicketCategory.OTHER.value)
    priority: Mapped[str] = mapped_column(String(20), default=TicketPriority.MEDIUM.value)
    status: Mapped[str] = mapped_column(String(30), default=TicketStatus.OPEN.value)
    # Empty until someone or something has assessed it; never guessed.
    sentiment: Mapped[str | None] = mapped_column(String(20))
    channel: Mapped[str] = mapped_column(String(20), default=Channel.WEB.value)
    ai_involvement: Mapped[str] = mapped_column(String(20), default=AIInvolvement.NONE.value)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)

    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    resolved_by: Mapped[str | None] = mapped_column(String(20))
    csat_score: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    customer: Mapped[Customer] = relationship()
    assignee: Mapped[User | None] = relationship()
    events: Mapped[list["TicketEvent"]] = relationship(
        back_populates="ticket", order_by="TicketEvent.occurred_at"
    )

    @property
    def reference(self) -> str:
        return f"TCK-{self.number}"


class TicketEvent(IdMixin, Base):
    """One step in a ticket's history. Append-only."""

    __tablename__ = "ticket_events"
    __table_args__ = (
        one_of("actor_kind", ActorKind),
        CheckConstraint("(actor_kind = 'user') = (actor_id IS NOT NULL)", name="actor_complete"),
        Index("ix_ticket_events_ticket_id_occurred_at", "ticket_id", "occurred_at"),
    )

    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id"))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actor_kind: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    event: Mapped[str] = mapped_column(String(60))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    ticket: Mapped[Ticket] = relationship(back_populates="events")
    actor: Mapped[User | None] = relationship()
