import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import Adapter, AppSettings, DbSession, require_any
from app.api.tickets import ticket_detail
from app.core.permissions import Permission
from app.models import User
from app.schemas.ai import ChatEnd, ChatMessage, Draft, EvaluationOut, Suggestion
from app.schemas.tickets import TicketDetail
from app.services import assistant, evaluations
from app.services.assistant import AI

router = APIRouter(prefix="/api/v1", tags=["ai"])


def get_ai(request: Request) -> AI:
    return request.app.state.ai


def limited(*permissions: Permission):
    """Permission to use AI, within the limit on requests per minute."""

    def dependency(
        request: Request, user: Annotated[User, Depends(require_any(*permissions))]
    ) -> User:
        request.app.state.ai_limiter.hit(user.id)
        return user

    return dependency


Assistant = Annotated[AI, Depends(get_ai)]
AIUser = Annotated[User, Depends(limited(Permission.AI_USE))]


@router.get("/ai/status")
def status(
    ai: Assistant, _: Annotated[User, Depends(require_any(Permission.TICKETS_READ))]
) -> dict[str, bool]:
    return {"ready": ai.model is not None}


@router.get("/ai/evaluations", dependencies=[Depends(require_any(Permission.AUDIT_READ))])
def list_evaluations(db: DbSession) -> list[EvaluationOut]:
    """The latest measured quality of each AI feature. Run by `app.cli evaluate-ai`."""
    return [EvaluationOut.model_validate(e) for e in evaluations.latest(db)]


@router.post("/tickets/{ticket_id}/chat")
def send_message(
    ticket_id: uuid.UUID,
    body: ChatMessage,
    db: DbSession,
    user: AIUser,
    ai: Assistant,
    adapter: Adapter,
    settings: AppSettings,
) -> TicketDetail:
    """Send a message as the customer. The reply is the last message of the returned ticket.

    If the AI cannot answer safely, the ticket is passed to a person.
    """
    assistant.chat(db, ai, user, ticket_id, body.text, adapter, settings)
    return ticket_detail(db, ticket_id)


@router.post("/tickets/{ticket_id}/chat/end")
def end_chat(
    ticket_id: uuid.UUID,
    body: ChatEnd,
    db: DbSession,
    _: Annotated[User, Depends(require_any(Permission.AI_USE))],
) -> TicketDetail:
    assistant.finish(db, ticket_id, body.rating)
    return ticket_detail(db, ticket_id)


@router.post("/tickets/{ticket_id}/classification")
def classify(ticket_id: uuid.UUID, db: DbSession, user: AIUser, ai: Assistant) -> Suggestion:
    """A suggestion only: category and priority change when a person accepts them."""
    return Suggestion(**assistant.classify(db, ai, user, ticket_id).model_dump(mode="json"))


@router.post("/tickets/{ticket_id}/draft")
def draft(ticket_id: uuid.UUID, db: DbSession, user: AIUser, ai: Assistant) -> Draft:
    text, citations = assistant.draft(db, ai, user, ticket_id)
    return Draft(text=text, citations=citations)
