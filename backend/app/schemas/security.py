import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.text import StorableText
from app.security.gate import MAX_CHARS


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: StorableText = Field(min_length=1, max_length=MAX_CHARS)


class SecurityEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    state: str
    reason: str
    rules: list[str]
    source: str
    text_length: int
    actor_id: uuid.UUID | None
    ticket_id: uuid.UUID | None
    request_id: str | None
