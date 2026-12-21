import uuid
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin, one_of


class DocumentStatus(StrEnum):
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"
    BLOCKED = "blocked"  # the security scan did not pass


class KnowledgeDocument(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (
        one_of("status", DocumentStatus),
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint(
            "status NOT IN ('failed', 'blocked') OR status_reason IS NOT NULL",
            name="problem_has_reason",
        ),
        CheckConstraint(
            "security_state IN ('safe', 'blocked', 'unknown')", name="security_state_valid"
        ),
        CheckConstraint(
            "NOT (status = 'ready' AND security_state = 'blocked')", name="ready_is_not_blocked"
        ),
        # The same file is not indexed twice.
        UniqueConstraint("sha256", "is_demo"),
    )

    title: Mapped[str] = mapped_column(String(300))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    is_demo: Mapped[bool] = mapped_column(default=False)
    security_state: Mapped[str] = mapped_column(String(20), default="unknown")
    status: Mapped[str] = mapped_column(
        String(20), default=DocumentStatus.PROCESSING.value, index=True
    )
    status_reason: Mapped[str | None] = mapped_column(String(300))
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)

    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", order_by="DocumentChunk.position", passive_deletes="all"
    )


class DocumentChunk(IdMixin, Base):
    """A passage of a document. Its ID is also its key in the vector store."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "position", name="uq_document_chunks_document_position"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_documents.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    heading: Mapped[str | None] = mapped_column(String(500))
    page: Mapped[int | None] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)

    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")
