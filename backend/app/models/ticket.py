"""Minimal customer and ticket records; Phase 5 adds the remaining support fields."""

import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin


class Customer(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "customers"

    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    is_demo: Mapped[bool] = mapped_column(default=False)


class Ticket(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "tickets"

    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    subject: Mapped[str] = mapped_column(String(300))
    # The only order that sensitive actions on this ticket may touch.
    order_reference: Mapped[str | None] = mapped_column(String(40))
    is_demo: Mapped[bool] = mapped_column(default=False)

    customer: Mapped[Customer] = relationship()
