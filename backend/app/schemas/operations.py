import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.text import StorableText


class OrderOut(BaseModel):
    mode: str
    is_real: bool
    reference: str
    status: str
    total: Decimal
    refundable: Decimal
    currency: str
    can_cancel: bool


class OperationDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    approval_id: uuid.UUID
    action: str
    order_reference: str
    mode: str
    status: str
    provider_reference: str | None
    detail: str | None
    created_at: datetime
    completed_at: datetime | None
    resolved_by_id: uuid.UUID | None


class ManualResolution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["confirmed", "failed"]
    evidence: Annotated[
        StorableText, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)
    ]
