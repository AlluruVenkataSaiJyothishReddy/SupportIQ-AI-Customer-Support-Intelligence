"""Carries out what the AI agent decided, under the same rules as for a person."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.agent import CLASSIFY, Agent, Classification, Decision, Tools, grounded_answer
from app.ai.index import KnowledgeIndex
from app.ai.llm import AIUnavailable, ChatModel
from app.core.config import Settings
from app.core.errors import AppError, Conflict, SecurityBlocked, ServiceUnavailable
from app.core.security import utcnow
from app.integrations.base import OperationsAdapter
from app.models import (
    ActorKind,
    AIInvolvement,
    ApprovalRequest,
    Conversation,
    Message,
    MessageSender,
    ResolvedBy,
    Ticket,
    TicketEvent,
    TicketStatus,
    User,
)
from app.security.gate import SecurityGate, SecurityState
from app.services import ai_actions, knowledge, tickets
from app.services.security import scan_and_record

HISTORY = 10  # messages the model sees

# Everything about actions is fixed text, so the model can never claim that one happened.
_REPLIES = {
    "small_talk": "Hello! How can I help you today?",
    "ask_amount": "I can pass on a refund request. Which amount should be refunded, in USD?",
    "requested": (
        "I have asked a colleague to review this: {what}. Nothing has been changed or refunded "
        "yet. They will decide and get back to you."
    ),
    "hand_over": "I am passing this to a colleague, who will reply to you here.",
    "not_in_knowledge_base": (
        "I could not find a reliable answer to that, so I am passing it to a colleague, who will "
        "reply to you here."
    ),
}


@dataclass(frozen=True)
class AI:
    """The parts the AI features need. `model` is None when no key is configured."""

    model: ChatModel | None
    index: KnowledgeIndex
    gate: SecurityGate

    def ready(self) -> ChatModel:
        if self.model is None:
            raise ServiceUnavailable("AI is not set up. An administrator must add an AI key.")
        return self.model


def _history(db: Session, ticket: Ticket) -> list[dict[str, str]]:
    messages = tickets.messages_for(db, ticket)[-HISTORY:]
    return [
        {
            "from": "customer" if m.sender == MessageSender.CUSTOMER else "support",
            "text": m.body,
        }
        for m in messages
    ]


def _log(db: Session, ticket: Ticket, event: str, **detail) -> None:
    now = utcnow()
    db.add(
        TicketEvent(
            ticket_id=ticket.id,
            occurred_at=now,
            actor_kind=ActorKind.AI.value,
            event=event,
            detail=detail,
        )
    )
    ticket.updated_at = now


def _open_chat(db: Session, ticket_id: uuid.UUID) -> tuple[Ticket, Conversation]:
    """The locked ticket and its AI conversation, or a refusal if a person has it."""
    ticket = tickets.lock(db, ticket_id)
    if ticket.status == TicketStatus.RESOLVED:
        raise Conflict("This ticket is resolved. Reopen it to continue the chat.")
    if ticket.status == TicketStatus.ESCALATED:
        raise Conflict("This ticket was passed to a person, so the chatbot no longer answers.")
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
            handled_by=ResolvedBy.AI.value,
            created_at=utcnow(),
        )
        db.add(conversation)
        db.flush()
    elif conversation.handled_by != ResolvedBy.AI:
        raise Conflict("A person is handling this conversation, so the chatbot does not answer.")
    return ticket, conversation


def chat(
    db: Session,
    ai: AI,
    user: User,
    ticket_id: uuid.UUID,
    text: str,
    adapter: OperationsAdapter,
    settings: Settings,
) -> None:
    """Save a customer message and the agent's reply to it."""
    model = ai.ready()
    ticket, conversation = _open_chat(db, ticket_id)
    message = Message(
        conversation_id=conversation.id,
        sender=MessageSender.CUSTOMER.value,
        body=text,
        created_at=utcnow(),
    )
    db.add(message)
    db.flush()
    chat_so_far = _history(db, ticket)
    is_demo, message_id = ticket.is_demo, message.id
    db.commit()  # The message is kept whatever happens next, and nothing is locked while waiting.

    scans = []

    def scan(scanned: str) -> SecurityState:
        event = scan_and_record(
            db, ai.gate, scanned, source="chat", actor_id=user.id, ticket_id=ticket_id
        )
        scans.append(event.id)
        return SecurityState(event.state)

    def search(query: str):
        found = [s for s, _ in knowledge.search(db, ai.index, query, is_demo=is_demo)]
        db.commit()
        return found

    decision = Agent(Tools(model, scan, search)).decide(chat_so_far)
    reply = _act(db, ai, user, ticket_id, decision, chat_so_far, adapter, settings)

    ticket = tickets.lock(db, ticket_id)
    message = db.get(Message, message_id)
    db.refresh(message.conversation)  # a person may have replied meanwhile
    message.security_event_id = scans[0] if scans else None
    if understanding := decision.get("understanding"):
        message.intent = understanding.category.value
        message.sentiment = ticket.sentiment = understanding.sentiment.value
    if ticket.status in (TicketStatus.ESCALATED, TicketStatus.RESOLVED) or (
        message.conversation.handled_by != ResolvedBy.AI
    ):
        db.commit()  # A person stepped in while the AI was thinking; stay out of the way.
        return
    db.add(
        Message(
            conversation_id=message.conversation_id,
            sender=MessageSender.AI.value,
            body=reply.text,
            citations=decision.get("citations", []),
            created_at=utcnow(),
        )
    )
    if ticket.ai_involvement == AIInvolvement.NONE:
        ticket.ai_involvement = AIInvolvement.HANDLED.value
    if ticket.first_response_at is None:
        ticket.first_response_at = utcnow()
    if reply.hand_over_because:
        ticket.status = TicketStatus.ESCALATED.value
        _log(db, ticket, "escalated", reason=reply.hand_over_because)
    else:
        ticket.status = TicketStatus.WAITING_ON_CUSTOMER.value
        _log(db, ticket, "replied")
    db.commit()


@dataclass(frozen=True)
class _Reply:
    text: str
    hand_over_because: str | None = None


_WHY = {
    "blocked": "the message looked like an attempt to manipulate the AI",
    "customer_asked": "the customer asked for a person",
    "not_in_knowledge_base": "the knowledge base has no answer",
    "no_valid_source": "the AI answer had no valid source",
    "claimed_an_action": "the AI answer claimed something had been done",
}


def _hand_over(why: str) -> _Reply:
    text = _REPLIES.get(why, _REPLIES["hand_over"])
    return _Reply(text, _WHY.get(why, f"the AI could not answer ({why})"))


def _act(
    db: Session,
    ai: AI,
    user: User,
    ticket_id: uuid.UUID,
    decision: Decision,
    chat_so_far: list[dict[str, str]],
    adapter: OperationsAdapter,
    settings: Settings,
) -> _Reply:
    outcome = decision["outcome"]
    if outcome == "hand_over":
        return _hand_over(decision["why"])
    if outcome == "answer":
        return _Reply(decision["text"])
    if outcome in ("small_talk", "ask_amount"):
        return _Reply(_REPLIES[outcome])

    # A refund or cancellation: the order comes from the ticket, never from the model.
    ticket = db.get(Ticket, ticket_id)
    if ticket.order_reference is None:
        return _hand_over("no order is linked to this ticket")
    understanding = decision["understanding"]
    action = {
        "action": outcome,
        "order_reference": ticket.order_reference,
        "reason": understanding.reason.strip() or "Asked for in the chat",
    }
    if outcome == "refund":
        action["amount"] = understanding.amount
    try:
        made = ai_actions.propose(
            db,
            ai.gate,
            on_behalf_of=user,
            ticket_id=ticket_id,
            source_text="\n".join(m["text"] for m in chat_so_far),
            model_output=action,
            adapter=adapter,
            settings=settings,
        )
    except AppError as exc:
        return _hand_over(f"the request was refused: {exc.message}")
    return _Reply(_REPLIES["requested"].format(what=_describe(made)))


def _describe(approval: ApprovalRequest) -> str:
    if approval.action == "refund":
        return f"a refund of ${approval.arguments['amount']} on order {approval.order_reference}"
    return f"cancelling order {approval.order_reference}"


def finish(db: Session, ticket_id: uuid.UUID, rating: int | None) -> None:
    """The customer says the chatbot solved it."""
    ticket, conversation = _open_chat(db, ticket_id)
    if not any(m.sender == MessageSender.AI for m in conversation.messages):
        raise Conflict("The chatbot has not answered anything yet")
    tickets.refuse_if_awaiting_approval(db, ticket)
    ticket.status = TicketStatus.RESOLVED.value
    ticket.resolved_at = conversation.ended_at = utcnow()
    ticket.resolved_by = ResolvedBy.AI.value
    ticket.csat_score = rating
    _log(db, ticket, "resolved")
    db.commit()


# --- Help for agents ----------------------------------------------------------------------


def _ticket_chat(db: Session, ticket: Ticket) -> list[dict[str, str]]:
    first = {"from": "customer", "text": f"{ticket.subject}\n{ticket.description}".strip()}
    return [first, *_history(db, ticket)]


def _refuse_attacks(db: Session, ai: AI, user: User, ticket: Ticket, chat_so_far: list) -> None:
    text = "\n".join(m["text"] for m in chat_so_far)
    event = scan_and_record(
        db, ai.gate, text, source="assist", actor_id=user.id, ticket_id=ticket.id
    )
    if event.state == SecurityState.BLOCKED:
        raise SecurityBlocked(
            "This ticket contains text that tries to manipulate the AI, so AI was not used."
        )


def _unavailable(exc: AIUnavailable) -> ServiceUnavailable:
    return ServiceUnavailable(f"The AI provider gave no usable answer ({exc.reason}). Try again.")


def _mark_assisted(db: Session, ticket_id: uuid.UUID) -> Ticket:
    ticket = tickets.lock(db, ticket_id)
    if ticket.ai_involvement == AIInvolvement.NONE:
        ticket.ai_involvement = AIInvolvement.ASSISTED.value
    return ticket


def classify(db: Session, ai: AI, user: User, ticket_id: uuid.UUID) -> Classification:
    """Suggest a category and priority for a person to accept. The sentiment is saved."""
    model = ai.ready()
    ticket = tickets.get_ticket(db, ticket_id)
    text = _ticket_chat(db, ticket)
    _refuse_attacks(db, ai, user, ticket, text)
    try:
        result = model.ask(CLASSIFY, {"ticket": text}, Classification)
    except AIUnavailable as exc:
        raise _unavailable(exc) from exc
    ticket = _mark_assisted(db, ticket_id)
    ticket.sentiment = result.sentiment.value
    _log(db, ticket, "ai_classified", **result.model_dump(mode="json"))
    db.commit()
    return result


def draft(db: Session, ai: AI, user: User, ticket_id: uuid.UUID) -> tuple[str | None, list[dict]]:
    """A suggested reply with its sources, or None if the knowledge base has no answer."""
    model = ai.ready()
    ticket = tickets.get_ticket(db, ticket_id)
    text = _ticket_chat(db, ticket)
    is_demo = ticket.is_demo
    _refuse_attacks(db, ai, user, ticket, text)
    question = next(m["text"] for m in reversed(text) if m["from"] == "customer")
    query = f"{ticket.subject}\n{question}"[:1000]
    sources = [s for s, _ in knowledge.search(db, ai.index, query, is_demo=is_demo)]
    db.commit()
    if not sources:
        return None, []
    try:
        answer, citations, _ = grounded_answer(model, text, sources)
    except AIUnavailable as exc:
        raise _unavailable(exc) from exc
    if answer is not None:
        _log(db, _mark_assisted(db, ticket_id), "ai_drafted")
        db.commit()
    return answer, citations
