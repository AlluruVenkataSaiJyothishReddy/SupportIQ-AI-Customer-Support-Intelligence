import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin, one_of
from app.models.ticket import Channel, Customer, ResolvedBy, Sentiment, Ticket
from app.models.user import User


class MessageSender(StrEnum):
    CUSTOMER = "customer"
    AI = "ai"
    AGENT = "agent"


class Conversation(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["customer_id", "is_demo"],
            ["customers.id", "customers.is_demo"],
            name="fk_conversations_customer_id_is_demo_customers",
            onupdate="CASCADE",
        ),
        # A conversation can only be attached to a ticket of the same customer.
        ForeignKeyConstraint(
            ["ticket_id", "customer_id"],
            ["tickets.id", "tickets.customer_id"],
            name="fk_conversations_ticket_id_customer_id_tickets",
        ),
        one_of("channel", Channel),
        one_of("handled_by", ResolvedBy),
        Index("ix_conversations_created_at", "created_at"),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(index=True)
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    is_demo: Mapped[bool] = mapped_column(default=False)
    channel: Mapped[str] = mapped_column(String(20), default=Channel.CHAT.value)
    handled_by: Mapped[str] = mapped_column(String(20))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    customer: Mapped[Customer] = relationship(overlaps="ticket")
    ticket: Mapped[Ticket | None] = relationship(overlaps="customer")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", order_by="Message.created_at"
    )


class Message(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        one_of("sender", MessageSender),
        one_of("sentiment", Sentiment),
        CheckConstraint("(sender = 'agent') = (author_id IS NOT NULL)", name="author_complete"),
        Index("ix_messages_conversation_id_created_at", "conversation_id", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"))
    sender: Mapped[str] = mapped_column(String(20))
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    intent: Mapped[str | None] = mapped_column(String(60))
    sentiment: Mapped[str | None] = mapped_column(String(20))
    # Knowledge chunks the answer was based on.
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    security_event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("security_events.id"))

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    author: Mapped[User | None] = relationship()
