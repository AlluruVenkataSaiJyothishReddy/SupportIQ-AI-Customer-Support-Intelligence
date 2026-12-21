import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

from app.models import Channel, TicketCategory, TicketPriority, TicketStatus
from app.schemas.actions import OrderReference
from app.schemas.ai import Citation
from app.schemas.text import StorableText

ShortText = Annotated[
    StorableText, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)
]
LongText = Annotated[
    StorableText, StringConstraints(strip_whitespace=True, min_length=2, max_length=8000)
]


class _FromModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CustomerSummary(_FromModel):
    id: uuid.UUID
    name: str
    company: str | None


class Person(_FromModel):
    id: uuid.UUID
    full_name: str


class TicketSummary(_FromModel):
    id: uuid.UUID
    reference: str
    created_at: datetime
    subject: str
    customer: CustomerSummary
    assignee: Person | None
    category: str
    priority: str
    status: str
    sentiment: str | None
    ai_involvement: str
    is_demo: bool


class TicketPage(BaseModel):
    total: int
    items: list[TicketSummary]


class EventOut(BaseModel):
    occurred_at: datetime
    actor: str
    event: str
    detail: dict[str, Any]


class MessageOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    sender: str
    author: str
    body: str
    sentiment: str | None
    citations: list[Citation] = []


class TicketDetail(TicketSummary):
    description: str
    channel: str
    order_reference: str | None
    customer_email: str
    first_response_at: datetime | None
    resolved_at: datetime | None
    resolved_by: str | None
    csat_score: int | None
    events: list[EventOut]
    messages: list[MessageOut]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TicketCreate(_Input):
    customer_name: ShortText
    customer_email: EmailStr
    subject: ShortText
    description: LongText
    channel: Channel = Channel.WEB
    category: TicketCategory = TicketCategory.OTHER
    priority: TicketPriority = TicketPriority.MEDIUM
    order_reference: OrderReference | None = None
    # "demo" is for trying the app with invented customers and orders.
    dataset: Literal["live", "demo"] = "live"


class TicketUpdate(_Input):
    """Send only what should change. `assignee_id: null` removes the assignee."""

    category: TicketCategory | None = None
    priority: TicketPriority | None = None
    # Escalating has its own endpoint, because it needs a reason.
    status: (
        Literal[
            TicketStatus.OPEN,
            TicketStatus.IN_PROGRESS,
            TicketStatus.WAITING_ON_CUSTOMER,
            TicketStatus.RESOLVED,
        ]
        | None
    ) = None
    assignee_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _says_something(self) -> "TicketUpdate":
        if not self.model_fields_set:
            raise ValueError("nothing to change")
        for name in self.model_fields_set - {"assignee_id"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be empty")
        return self


class Escalation(_Input):
    reason: Annotated[
        StorableText, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)
    ]


class Reply(_Input):
    body: LongText


class ConversationSummary(BaseModel):
    id: uuid.UUID
    created_at: datetime
    customer: CustomerSummary
    channel: str
    handled_by: str
    ended_at: datetime | None
    ticket_id: uuid.UUID | None
    ticket_reference: str | None
    preview: str
    is_demo: bool


class ConversationPage(BaseModel):
    total: int
    items: list[ConversationSummary]


class ConversationDetail(ConversationSummary):
    messages: list[MessageOut]


SearchText = Annotated[StorableText, Field(max_length=100)]
