import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Query, Request, UploadFile
from pydantic import StringConstraints
from sqlalchemy import select

from app.api.ai import Assistant, limited
from app.api.deps import DbSession, require_any
from app.core.permissions import Permission
from app.models import DocumentChunk, User
from app.schemas.ai import DocumentOut, PassageOut, SearchResult
from app.schemas.text import StorableText
from app.services import knowledge
from app.services.analytics import DataSet

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])

READ = [Depends(require_any(Permission.KNOWLEDGE_READ))]
Title = Annotated[StorableText, StringConstraints(strip_whitespace=True, max_length=300)]


def _describe(document, passages: int) -> DocumentOut:
    return DocumentOut(
        **{f: getattr(document, f) for f in DocumentOut.model_fields if f != "passages"},
        passages=passages,
    )


@router.get("/documents", dependencies=READ)
def list_documents(db: DbSession, dataset: DataSet) -> list[DocumentOut]:
    found = knowledge.list_documents(db, is_demo=dataset is DataSet.DEMO)
    return [_describe(d, n) for d, n in found]


@router.post("/documents", status_code=202)
def add_document(
    request: Request,
    tasks: BackgroundTasks,
    db: DbSession,
    ai: Assistant,
    user: Annotated[User, Depends(limited(Permission.KNOWLEDGE_MANAGE))],
    file: UploadFile,
    dataset: Annotated[DataSet, Form()],
    title: Annotated[Title | None, Form()] = None,
) -> DocumentOut:
    """Returns at once with status `processing`; the document is read in the background."""
    data = file.file.read(knowledge.MAX_BYTES + 1)
    document = knowledge.add_document(
        db, user, file.filename or "", data, title, is_demo=dataset is DataSet.DEMO
    )
    sessions = request.app.state.session_factory

    def process(document_id: uuid.UUID) -> None:
        with sessions() as session:
            knowledge.process(session, ai.index, ai.gate, document_id, data)

    tasks.add_task(process, document.id)
    return _describe(document, 0)


@router.get("/documents/{document_id}/passages", dependencies=READ)
def passages(document_id: uuid.UUID, db: DbSession) -> list[PassageOut]:
    knowledge.get_document(db, document_id)
    chunks = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.position)
    )
    return [PassageOut.model_validate(c, from_attributes=True) for c in chunks]


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(
    document_id: uuid.UUID,
    db: DbSession,
    ai: Assistant,
    user: Annotated[User, Depends(require_any(Permission.KNOWLEDGE_MANAGE))],
) -> None:
    knowledge.delete_document(db, ai.index, user, document_id)


@router.get("/search", dependencies=READ)
def search(
    db: DbSession,
    ai: Assistant,
    dataset: DataSet,
    q: Annotated[StorableText, Query(min_length=2, max_length=500)],
) -> list[SearchResult]:
    """What the AI would be given to answer this question. Needs no AI key."""
    found = knowledge.search(db, ai.index, q, is_demo=dataset is DataSet.DEMO)
    return [
        SearchResult(**source.citation(n), similarity=round(score, 3))
        for n, (source, score) in enumerate(found, start=1)
    ]
