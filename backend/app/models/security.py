import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin


class SecurityEvent(IdMixin, CreatedAtMixin, Base):
    """Result of one scan. Append-only, and never stores the scanned text."""

    __tablename__ = "security_events"
    __table_args__ = (
        CheckConstraint("state IN ('safe', 'blocked', 'unknown')", name="state_valid"),
    )

    state: Mapped[str] = mapped_column(String(20), index=True)
    reason: Mapped[str] = mapped_column(String(60))
    rules: Mapped[list[str]] = mapped_column(JSONB, default=list)
    source: Mapped[str] = mapped_column(String(40))
    text_length: Mapped[int] = mapped_column(Integer)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tickets.id"), index=True)
    request_id: Mapped[str | None] = mapped_column(String(64))
