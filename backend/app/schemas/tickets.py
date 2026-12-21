import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CustomerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    company: str | None


class TicketSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference: str
    created_at: datetime
    subject: str
    customer: CustomerSummary
    category: str
    priority: str
    status: str
    ai_involvement: str
    is_demo: bool


class TicketPage(BaseModel):
    dataset: str
    total: int
    items: list[TicketSummary]
