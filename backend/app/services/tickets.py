import uuid
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import Conflict, InvalidAction, NotFound, PermissionDenied
from app.core.permissions import Permission
from app.core.security import utcnow
from app.models import (
    ActorKind,
    AIInvolvement,
    ApprovalRequest,
    ApprovalStatus,
    Conversation,
    Customer,
    Message,
    MessageSender,
    ResolvedBy,
    Ticket,
    TicketCategory,
    TicketEvent,
    TicketPriority,
    TicketStatus,
    User,
)
from app.schemas.tickets import TicketCreate, TicketUpdate
from app.services.analytics import DataSet


def _like(text: str) -> str:
    """A 'contains' pattern in which the user's own % and _ are ordinary characters."""
    escaped = text.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
    return f"%{escaped}%"


def _search(query: Select, text: str) -> Select:
    pattern = _like(text)
    matches = [
        Ticket.subject.ilike(pattern),
        Ticket.order_reference.ilike(pattern),
        Customer.name.ilike(pattern),
        Customer.email.ilike(pattern),
    ]
    number = text.upper().removeprefix("TCK-")
    if number.isascii() and number.isdigit() and len(number) <= 9:
        matches.append(Ticket.number == int(number))
    return query.where(or_(*matches))


def list_tickets(
    db: Session,
    dataset: DataSet,
    limit: int,
    offset: int,
    *,
    search: str | None = None,
    status: TicketStatus | None = None,
    priority: TicketPriority | None = None,
    category: TicketCategory | None = None,
    assignee_id: uuid.UUID | None = None,
    unresolved: bool = False,
) -> tuple[int, list[Ticket]]:
    query = select(Ticket).join(Ticket.customer).where(Ticket.is_demo == (dataset is DataSet.DEMO))
    for column, wanted in (
        (Ticket.status, status),
        (Ticket.priority, priority),
        (Ticket.category, category),
        (Ticket.assignee_id, assignee_id),
    ):
        if wanted is not None:
            query = query.where(column == wanted)
    if unresolved:
        query = query.where(Ticket.status != TicketStatus.RESOLVED)
    if search and search.strip():
        query = _search(query, search.strip())

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(
        query.options(joinedload(Ticket.customer), joinedload(Ticket.assignee))
        .order_by(Ticket.created_at.desc(), Ticket.number.desc())
        .limit(limit)
        .offset(offset)
    )
    return total, list(items)


def get_ticket(db: Session, ticket_id: uuid.UUID) -> Ticket:
    ticket = db.get(
        Ticket,
        ticket_id,
        options=[selectinload(Ticket.events), joinedload(Ticket.customer)],
        populate_existing=True,
    )
    if ticket is None:
        raise NotFound("Ticket not found")
    return ticket


def messages_for(db: Session, ticket: Ticket) -> list[Message]:
    return list(
        db.scalars(
            select(Message)
            .join(Message.conversation)
            .where(Conversation.ticket_id == ticket.id)
            .options(joinedload(Message.author))
            .order_by(Message.created_at, Message.id)
        )
    )


def assignable_users(db: Session, dataset: DataSet) -> list[User]:
    """Active people whose role lets them work on tickets."""
    users = db.scalars(
        select(User)
        .where(User.is_active, User.is_demo == (dataset is DataSet.DEMO))
        .order_by(User.full_name)
    )
    return [u for u in users if Permission.TICKETS_WRITE in u.permissions]


def lock(db: Session, ticket_id: uuid.UUID) -> Ticket:
    ticket = db.scalar(
        select(Ticket)
        .where(Ticket.id == ticket_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if ticket is None:
        raise NotFound("Ticket not found")
    return ticket


def _log(db: Session, ticket: Ticket, user: User, event: str, **detail: Any) -> None:
    now = utcnow()
    db.add(
        TicketEvent(
            ticket_id=ticket.id,
            occurred_at=now,
            actor_kind=ActorKind.USER.value,
            actor_id=user.id,
            event=event,
            detail=detail,
        )
    )
    ticket.updated_at = now


def create(db: Session, user: User, data: TicketCreate) -> Ticket:
    is_demo = data.dataset == "demo"
    email = data.customer_email.lower()
    customer = db.scalar(select(Customer).where(Customer.email == email))
    if customer is None:
        customer = Customer(name=data.customer_name, email=email, is_demo=is_demo)
        db.add(customer)
    elif customer.is_demo != is_demo:
        kind = "demo" if customer.is_demo else "real"
        raise Conflict(f"This email address belongs to a {kind} customer. Use a different one.")
    ticket = Ticket(
        id=uuid.uuid4(),
        customer=customer,
        is_demo=is_demo,
        created_at=utcnow(),
        **data.model_dump(exclude={"customer_name", "customer_email", "dataset"}, mode="json"),
    )
    db.add(ticket)
    try:
        db.flush()
    except IntegrityError as exc:  # the same new customer was added at the same moment
        raise Conflict("This customer was just added by someone else. Try again.") from exc
    _log(db, ticket, user, "created")
    db.commit()
    return ticket


def update(db: Session, user: User, ticket_id: uuid.UUID, changes: TicketUpdate) -> Ticket:
    ticket = lock(db, ticket_id)
    for name in ("category", "priority"):
        value = getattr(changes, name)
        if value is not None and value != getattr(ticket, name):
            _log(
                db, ticket, user, f"{name}_changed", **{"from": getattr(ticket, name), "to": value}
            )
            setattr(ticket, name, value.value)
    if "assignee_id" in changes.model_fields_set:
        _assign(db, user, ticket, changes.assignee_id)
    if changes.status is not None and changes.status != ticket.status:
        _set_status(db, user, ticket, changes.status)
    db.commit()
    return ticket


def _assign(db: Session, user: User, ticket: Ticket, assignee_id: uuid.UUID | None) -> None:
    if assignee_id == ticket.assignee_id:
        return
    taking = assignee_id == user.id and ticket.assignee_id is None
    releasing = assignee_id is None and ticket.assignee_id == user.id
    if not (taking or releasing) and Permission.TICKETS_ASSIGN not in user.permissions:
        raise PermissionDenied("Only a manager can assign tickets to other people")
    assignee = None
    if assignee_id is not None:
        assignee = db.get(User, assignee_id)
        if (
            assignee is None
            or not assignee.is_active
            or Permission.TICKETS_WRITE not in assignee.permissions
        ):
            raise InvalidAction("This person cannot be given tickets")
    ticket.assignee_id = assignee_id
    _log(db, ticket, user, "assigned", to=assignee.full_name if assignee else None)


def refuse_if_awaiting_approval(db: Session, ticket: Ticket) -> None:
    waiting = db.scalar(
        select(ApprovalRequest.id).where(
            ApprovalRequest.ticket_id == ticket.id,
            ApprovalRequest.status == ApprovalStatus.PENDING,
            ApprovalRequest.expires_at > utcnow(),
        )
    )
    if waiting:
        raise Conflict("A request on this ticket is still waiting for approval")


def _set_status(db: Session, user: User, ticket: Ticket, status: TicketStatus) -> None:
    before = ticket.status
    if status is TicketStatus.RESOLVED:
        refuse_if_awaiting_approval(db, ticket)
        ticket.resolved_at = utcnow()
        ticket.resolved_by = ResolvedBy.HUMAN.value
    elif before == TicketStatus.RESOLVED:
        # The history keeps the earlier resolution.
        ticket.resolved_at = ticket.resolved_by = ticket.csat_score = None
    ticket.status = status.value
    if status is TicketStatus.RESOLVED:
        _log(db, ticket, user, "resolved")
    elif before == TicketStatus.RESOLVED:
        _log(db, ticket, user, "reopened")
    else:
        _log(db, ticket, user, "status_changed", **{"from": before, "to": status.value})


def escalate(db: Session, user: User, ticket_id: uuid.UUID, reason: str) -> Ticket:
    ticket = lock(db, ticket_id)
    if ticket.status == TicketStatus.RESOLVED:
        raise Conflict("Reopen the ticket before escalating it")
    if ticket.status == TicketStatus.ESCALATED:
        raise Conflict("This ticket is already escalated")
    ticket.status = TicketStatus.ESCALATED.value
    _log(db, ticket, user, "escalated", reason=reason)
    db.commit()
    return ticket


def reply(db: Session, user: User, ticket_id: uuid.UUID, body: str) -> Ticket:
    """Record an agent's reply. Nothing is sent: there is no email or chat integration."""
    ticket = lock(db, ticket_id)
    if ticket.status == TicketStatus.RESOLVED:
        raise Conflict("Reopen the ticket before replying")
    now = utcnow()
    conversation = db.scalar(
        select(Conversation)
        .where(Conversation.ticket_id == ticket.id)
        .order_by(Conversation.created_at.desc())
        .limit(1)
    )
    if conversation is None:
        conversation = Conversation(
            customer_id=ticket.customer_id,
            ticket_id=ticket.id,
            is_demo=ticket.is_demo,
            channel=ticket.channel,
            handled_by=ResolvedBy.HUMAN.value,
            created_at=now,
        )
        db.add(conversation)
        db.flush()
    db.add(
        Message(
            conversation_id=conversation.id,
            sender=MessageSender.AGENT.value,
            author_id=user.id,
            body=body,
            created_at=now,
        )
    )
    conversation.handled_by = ResolvedBy.HUMAN.value
    if ticket.ai_involvement == AIInvolvement.HANDLED:
        ticket.ai_involvement = AIInvolvement.ASSISTED.value  # a person has taken over
    if ticket.first_response_at is None:
        ticket.first_response_at = now
    if ticket.status in (TicketStatus.OPEN, TicketStatus.IN_PROGRESS):
        ticket.status = TicketStatus.WAITING_ON_CUSTOMER.value
    _log(db, ticket, user, "replied")
    db.commit()
    return ticket


# --- Conversations ------------------------------------------------------------------------


def list_conversations(
    db: Session,
    dataset: DataSet,
    limit: int,
    offset: int,
    *,
    handled_by: ResolvedBy | None = None,
    search: str | None = None,
) -> tuple[int, list[Conversation]]:
    query = (
        select(Conversation)
        .join(Conversation.customer)
        .where(Conversation.is_demo == (dataset is DataSet.DEMO))
    )
    if handled_by is not None:
        query = query.where(Conversation.handled_by == handled_by)
    if search and search.strip():
        pattern = _like(search.strip())
        said = select(Message.id).where(
            Message.conversation_id == Conversation.id, Message.body.ilike(pattern)
        )
        query = query.where(or_(Customer.name.ilike(pattern), said.exists()))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(
        query.options(
            joinedload(Conversation.customer),
            joinedload(Conversation.ticket),
            selectinload(Conversation.messages),
        )
        .order_by(Conversation.created_at.desc(), Conversation.id)
        .limit(limit)
        .offset(offset)
    )
    return total, list(items)


def get_conversation(db: Session, conversation_id: uuid.UUID) -> Conversation:
    conversation = db.get(
        Conversation,
        conversation_id,
        options=[selectinload(Conversation.messages).joinedload(Message.author)],
    )
    if conversation is None:
        raise NotFound("Conversation not found")
    return conversation
