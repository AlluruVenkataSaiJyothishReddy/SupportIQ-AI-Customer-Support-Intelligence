from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin, one_of


class EvaluationKind(StrEnum):
    CLASSIFICATION = "classification"
    RETRIEVAL = "retrieval"
    ANSWER_QUALITY = "answer_quality"
    INJECTION_DETECTION = "injection_detection"


class EvaluationStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    NOT_RUN = "not_run"


class AIEvaluation(IdMixin, CreatedAtMixin, Base):
    """A measured result. An evaluation that did not finish can never hold scores."""

    __tablename__ = "ai_evaluations"
    __table_args__ = (
        one_of("kind", EvaluationKind),
        one_of("status", EvaluationStatus),
        CheckConstraint(
            "CASE WHEN status = 'completed' THEN scores IS NOT NULL AND sample_count > 0 "
            "ELSE scores IS NULL AND status_reason IS NOT NULL END",
            name="scores_only_when_completed",
        ),
    )

    kind: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(20))
    status_reason: Mapped[str | None] = mapped_column(String(300))
    model: Mapped[str] = mapped_column(String(200))
    dataset: Mapped[str] = mapped_column(String(200))
    sample_count: Mapped[int] = mapped_column(Integer, default=0)
    scores: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
