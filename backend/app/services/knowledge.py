import hashlib
import logging
import uuid
from pathlib import PurePath

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.ai.agent import Source
from app.ai.documents import Passage, UnreadableDocument, read_pages, split
from app.ai.index import KnowledgeIndex
from app.core.errors import Conflict, InvalidAction, NotFound
from app.models import DocumentChunk, DocumentStatus, KnowledgeDocument, User
from app.security.gate import MAX_CHARS, SecurityGate, SecurityState
from app.services import audit
from app.services.security import scan_and_record

logger = logging.getLogger(__name__)

CONTENT_TYPES = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown"}
MAX_BYTES = 5 * 1024 * 1024
RESULTS = 4
# Chosen on the "tune" questions in evaluation/retrieval.json. On purpose a little low: a wrongly
# refused question goes to a person for nothing, while the model can still decline an odd passage.
MIN_SIMILARITY = 0.25
# Each scan is an AI request. A longer document keeps the state "unknown".
MAX_SCANS = 30


def add_document(
    db: Session, user: User, filename: str, data: bytes, title: str | None, *, is_demo: bool
) -> KnowledgeDocument:
    """Record the upload. `process` then reads and indexes it."""
    name = PurePath(filename.replace("\\", "/")).name[-255:]
    content_type = CONTENT_TYPES.get(PurePath(name).suffix.lower())
    if content_type is None:
        raise InvalidAction("Only PDF, TXT and MD files can be added")
    if not data:
        raise InvalidAction("The file is empty")
    if len(data) > MAX_BYTES:
        raise InvalidAction(f"The file is larger than {MAX_BYTES // 1024 // 1024} MB")
    if content_type == "application/pdf" and not data.startswith(b"%PDF-"):
        raise InvalidAction("This is not a PDF file")
    digest = hashlib.sha256(data).hexdigest()
    existing = db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.sha256 == digest, KnowledgeDocument.is_demo == is_demo
        )
    )
    if existing is not None:
        if existing.status != DocumentStatus.FAILED:
            raise Conflict(f"This file was already added as “{existing.title}”")
        db.delete(existing)  # try again
        db.flush()
    document = KnowledgeDocument(
        id=uuid.uuid4(),
        title=(title or "").strip() or PurePath(name).stem,
        filename=name,
        content_type=content_type,
        size_bytes=len(data),
        sha256=digest,
        uploaded_by_id=user.id,
        is_demo=is_demo,
        security_state=SecurityState.UNKNOWN.value,
    )
    db.add(document)
    try:
        db.flush()
    except IntegrityError as exc:
        raise Conflict("This file is already being added") from exc
    audit.record(
        db,
        "knowledge.add",
        "success",
        actor_id=user.id,
        target_type="document",
        target_id=document.id,
        title=document.title,
        filename=name,
    )
    db.commit()
    return document


def process(
    db: Session, index: KnowledgeIndex, gate: SecurityGate, document_id: uuid.UUID, data: bytes
) -> None:
    """Read, check, split and index a document. Always leaves it ready, failed or blocked."""
    try:
        _process(db, index, gate, document_id, data)
    except UnreadableDocument as exc:
        db.rollback()
        _finish(db, document_id, DocumentStatus.FAILED, reason=str(exc))
    except Exception:
        logger.exception("Processing document %s failed", document_id)
        db.rollback()
        _finish(db, document_id, DocumentStatus.FAILED, reason="An unexpected error occurred")


def _process(
    db: Session, index: KnowledgeIndex, gate: SecurityGate, document_id: uuid.UUID, data: bytes
) -> None:
    document = db.get(KnowledgeDocument, document_id)
    if document is None:
        return
    passages = split(read_pages(data, document.content_type))
    state = _scan(db, gate, passages, document.uploaded_by_id)
    if state is SecurityState.BLOCKED:
        reason = "It contains text that tries to give the AI hidden instructions"
        _finish(db, document_id, DocumentStatus.BLOCKED, state, reason)
        return
    document = db.get(KnowledgeDocument, document_id, populate_existing=True)
    if document is None:  # deleted in the meantime
        return
    chunks = [
        DocumentChunk(
            id=uuid.uuid4(),
            document_id=document_id,
            position=i,
            heading=p.heading,
            page=p.page,
            content=p.content,
        )
        for i, p in enumerate(passages)
    ]
    index.add([(c.id, c.content) for c in chunks], is_demo=document.is_demo)
    db.add_all(chunks)
    document.status = DocumentStatus.READY.value
    document.security_state = state.value
    db.commit()


def _scan(
    db: Session, gate: SecurityGate, passages: list[Passage], user_id: uuid.UUID
) -> SecurityState:
    """Safe only if every part was checked and found safe."""
    parts, current = [], ""
    for p in passages:
        text = f"{p.heading or ''}\n{p.content}\n"
        if len(current) + len(text) > MAX_CHARS:
            parts.append(current)
            current = ""
        current += text
    parts.append(current)
    result = SecurityState.SAFE if len(parts) <= MAX_SCANS else SecurityState.UNKNOWN
    for number, part in enumerate(parts):
        # Past the limit only the rules run, which need no AI request.
        checker = gate if number < MAX_SCANS else SecurityGate(None)
        event = scan_and_record(db, checker, part, source="document", actor_id=user_id)
        if event.state == SecurityState.BLOCKED:
            return SecurityState.BLOCKED
        if event.state != SecurityState.SAFE:
            result = SecurityState.UNKNOWN
    return result


def _finish(
    db: Session,
    document_id: uuid.UUID,
    status: DocumentStatus,
    state: SecurityState = SecurityState.UNKNOWN,
    reason: str | None = None,
) -> None:
    db.execute(
        update(KnowledgeDocument)
        .where(KnowledgeDocument.id == document_id)
        .values(status=status.value, security_state=state.value, status_reason=reason)
    )
    db.commit()


def fail_interrupted(db: Session) -> None:
    """At startup nothing can still be processing, because uploads are processed in memory."""
    db.execute(
        update(KnowledgeDocument)
        .where(KnowledgeDocument.status == DocumentStatus.PROCESSING)
        .values(
            status=DocumentStatus.FAILED.value,
            status_reason="The server stopped while reading it. Add the file again.",
        )
    )
    db.commit()


def list_documents(db: Session, *, is_demo: bool) -> list[tuple[KnowledgeDocument, int]]:
    passages = (
        select(func.count())
        .where(DocumentChunk.document_id == KnowledgeDocument.id)
        .correlate(KnowledgeDocument)
        .scalar_subquery()
    )
    query = (
        select(KnowledgeDocument, passages)
        .where(KnowledgeDocument.is_demo == is_demo)
        .order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id)
    )
    return [(d, n) for d, n in db.execute(query)]


def get_document(db: Session, document_id: uuid.UUID) -> KnowledgeDocument:
    document = db.get(KnowledgeDocument, document_id)
    if document is None:
        raise NotFound("Document not found")
    return document


def delete_document(db: Session, index: KnowledgeIndex, user: User, document_id: uuid.UUID) -> None:
    document = get_document(db, document_id)
    if document.status == DocumentStatus.PROCESSING:
        raise Conflict("Wait until the document has been processed")
    keys = list(
        db.scalars(select(DocumentChunk.id).where(DocumentChunk.document_id == document_id))
    )
    audit.record(
        db,
        "knowledge.delete",
        "success",
        actor_id=user.id,
        target_type="document",
        target_id=document_id,
        title=document.title,
    )
    db.delete(document)
    db.commit()
    try:
        index.remove(keys)
    except Exception:  # harmless: search ignores vectors whose passage is gone
        logger.exception("Could not remove vectors of document %s", document_id)


def search(
    db: Session,
    index: KnowledgeIndex,
    text: str,
    *,
    is_demo: bool,
    limit: int = RESULTS,
    minimum: float = MIN_SIMILARITY,
) -> list[tuple[Source, float]]:
    """Passages about `text`, best first. Empty when nothing is similar enough."""
    ready = (
        select(DocumentChunk)
        .join(DocumentChunk.document)
        .where(
            KnowledgeDocument.status == DocumentStatus.READY, KnowledgeDocument.is_demo == is_demo
        )
    )
    if db.scalar(select(ready.exists())) and index.count() == 0:
        rebuild_index(db, index)  # the index folder was deleted or never copied
    # Ask for more than needed, in case some belong to deleted documents.
    similar = {
        key: score
        for key, score in index.search(text, is_demo=is_demo, limit=limit * 3)
        if score >= minimum
    }
    chunks = db.scalars(
        ready.where(DocumentChunk.id.in_(similar)).options(joinedload(DocumentChunk.document))
    )
    best = sorted(chunks, key=lambda c: -similar[c.id])[:limit]
    return [
        (
            Source(
                chunk_id=str(c.id),
                document_id=str(c.document_id),
                title=c.document.title,
                heading=c.heading,
                page=c.page,
                content=c.content,
            ),
            similar[c.id],
        )
        for c in best
    ]


def rebuild_index(db: Session, index: KnowledgeIndex) -> int:
    chunks = db.scalars(
        select(DocumentChunk)
        .join(DocumentChunk.document)
        .where(KnowledgeDocument.status == DocumentStatus.READY)
        .options(joinedload(DocumentChunk.document))
    ).all()
    # Leftovers are never shown, but enough of them would crowd real passages out of the results.
    index.remove_all_except(set(db.scalars(select(DocumentChunk.id))))
    for demo in (False, True):
        index.add(
            [(c.id, c.content) for c in chunks if c.document.is_demo is demo],
            is_demo=demo,
        )
    return len(chunks)
