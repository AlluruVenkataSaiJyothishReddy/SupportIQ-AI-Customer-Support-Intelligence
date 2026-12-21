import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession, require_any
from app.core.permissions import Permission
from app.models import (
    ActorKind,
    Conversation,
    Message,
    ResolvedBy,
    Ticket,
    TicketCategory,
    TicketPriority,
    TicketStatus,
    User,
)
from app.schemas.tickets import (
    ConversationDetail,
    ConversationPage,
    ConversationSummary,
    Escalation,
    EventOut,
    MessageOut,
    Person,
    Reply,
    SearchText,
    TicketCreate,
    TicketDetail,
    TicketPage,
    TicketSummary,
    TicketUpdate,
)
from app.services import tickets
from app.services.analytics import DataSet, default_dataset

router = APIRouter(prefix="/api/v1", tags=["tickets"])

READ = [Depends(require_any(Permission.TICKETS_READ))]
Writer = Annotated[User, Depends(require_any(Permission.TICKETS_WRITE))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]


def _message(message: Message, customer_name: str) -> MessageOut:
    if message.sender == "customer":
        author = customer_name
    else:
        author = message.author.full_name if message.author else "AI assistant"
    return MessageOut(
        id=message.id,
        created_at=message.created_at,
        sender=message.sender,
        author=author,
        body=message.body,
        sentiment=message.sentiment,
        citations=message.citations or [],
    )


def ticket_detail(db: DbSession, ticket_id: uuid.UUID) -> TicketDetail:
    ticket: Ticket = tickets.get_ticket(db, ticket_id)
    system = {ActorKind.AI: "AI assistant", ActorKind.SYSTEM: "System"}
    return TicketDetail(
        **TicketSummary.model_validate(ticket).model_dump(),
        description=ticket.description,
        channel=ticket.channel,
        order_reference=ticket.order_reference,
        customer_email=ticket.customer.email,
        first_response_at=ticket.first_response_at,
        resolved_at=ticket.resolved_at,
        resolved_by=ticket.resolved_by,
        csat_score=ticket.csat_score,
        events=[
            EventOut(
                occurred_at=e.occurred_at,
                actor=e.actor.full_name if e.actor else system[ActorKind(e.actor_kind)],
                event=e.event,
                detail=e.detail,
            )
            for e in ticket.events
        ],
        messages=[_message(m, ticket.customer.name) for m in tickets.messages_for(db, ticket)],
    )


@router.get("/tickets", dependencies=READ)
def list_tickets(
    db: DbSession,
    dataset: DataSet | None = None,
    search: SearchText | None = None,
    status: TicketStatus | None = None,
    priority: TicketPriority | None = None,
    category: TicketCategory | None = None,
    assignee_id: uuid.UUID | None = None,
    unresolved: bool = False,
    limit: Limit = 25,
    offset: Offset = 0,
) -> TicketPage:
    total, items = tickets.list_tickets(
        db,
        dataset or default_dataset(db),
        limit,
        offset,
        search=search,
        status=status,
        priority=priority,
        category=category,
        assignee_id=assignee_id,
        unresolved=unresolved,
    )
    return TicketPage(total=total, items=[TicketSummary.model_validate(t) for t in items])


@router.post("/tickets", status_code=201)
def create_ticket(body: TicketCreate, db: DbSession, user: Writer) -> TicketDetail:
    return ticket_detail(db, tickets.create(db, user, body).id)


@router.get("/tickets/{ticket_id}", dependencies=READ)
def get_ticket(ticket_id: uuid.UUID, db: DbSession) -> TicketDetail:
    return ticket_detail(db, ticket_id)


@router.patch("/tickets/{ticket_id}")
def update_ticket(
    ticket_id: uuid.UUID, body: TicketUpdate, db: DbSession, user: Writer
) -> TicketDetail:
    tickets.update(db, user, ticket_id, body)
    return ticket_detail(db, ticket_id)


@router.post("/tickets/{ticket_id}/escalate")
def escalate_ticket(
    ticket_id: uuid.UUID, body: Escalation, db: DbSession, user: Writer
) -> TicketDetail:
    tickets.escalate(db, user, ticket_id, body.reason)
    return ticket_detail(db, ticket_id)


@router.post("/tickets/{ticket_id}/replies")
def reply_to_ticket(ticket_id: uuid.UUID, body: Reply, db: DbSession, user: Writer) -> TicketDetail:
    """Records the reply on the ticket. It is not sent to the customer."""
    tickets.reply(db, user, ticket_id, body.body)
    return ticket_detail(db, ticket_id)


@router.get("/assignable-users", dependencies=[Depends(require_any(Permission.TICKETS_ASSIGN))])
def assignable_users(db: DbSession, dataset: DataSet) -> list[Person]:
    return [Person.model_validate(u) for u in tickets.assignable_users(db, dataset)]


def _conversation(c: Conversation) -> dict:
    return {
        "id": c.id,
        "created_at": c.created_at,
        "customer": c.customer,
        "channel": c.channel,
        "handled_by": c.handled_by,
        "ended_at": c.ended_at,
        "ticket_id": c.ticket_id,
        "ticket_reference": c.ticket.reference if c.ticket else None,
        "preview": c.messages[0].body[:140] if c.messages else "",
        "is_demo": c.is_demo,
    }


@router.get("/conversations", dependencies=READ)
def list_conversations(
    db: DbSession,
    dataset: DataSet | None = None,
    handled_by: ResolvedBy | None = None,
    search: SearchText | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> ConversationPage:
    total, items = tickets.list_conversations(
        db,
        dataset or default_dataset(db),
        limit,
        offset,
        handled_by=handled_by,
        search=search,
    )
    return ConversationPage(
        total=total,
        items=[ConversationSummary.model_validate(_conversation(c)) for c in items],
    )


@router.get("/conversations/{conversation_id}", dependencies=READ)
def get_conversation(conversation_id: uuid.UUID, db: DbSession) -> ConversationDetail:
    c = tickets.get_conversation(db, conversation_id)
    return ConversationDetail(
        **ConversationSummary.model_validate(_conversation(c)).model_dump(),
        messages=[_message(m, c.customer.name) for m in c.messages],
    )
