import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.text import StorableText


class Citation(BaseModel):
    number: int
    document_id: str
    title: str
    heading: str | None
    page: int | None
    excerpt: str


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[
        StorableText, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]


class ChatEnd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int | None = Field(default=None, ge=1, le=5)


class Suggestion(BaseModel):
    category: str
    priority: str
    sentiment: str
    reason: str


class Draft(BaseModel):
    text: str | None
    citations: list[Citation]


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    filename: str
    size_bytes: int
    status: str
    status_reason: str | None
    security_state: str
    created_at: datetime
    passages: int


class PassageOut(BaseModel):
    position: int
    heading: str | None
    page: int | None
    content: str


class SearchResult(Citation):
    similarity: float


class EvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: str
    status: str
    status_reason: str | None
    model: str
    dataset: str
    sample_count: int
    scores: dict[str, float] | None
    created_at: datetime
