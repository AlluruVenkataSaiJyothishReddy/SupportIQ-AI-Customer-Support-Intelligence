"""Invented data for demonstrations. Everything here is marked `is_demo` and uses example.com.

The history is generated from a fixed seed, so the numbers are repeatable, but they are made up:
they describe no real customer, agent or AI model. AI evaluations are never invented.
"""

import random
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.ai.index import KnowledgeIndex
from app.core.errors import Conflict
from app.core.permissions import RoleName
from app.core.security import utcnow
from app.integrations.demo import DEMO_CUSTOMER_EMAIL
from app.models import (
    ActorKind,
    AIInvolvement,
    Channel,
    Conversation,
    Customer,
    DocumentStatus,
    Message,
    MessageSender,
    ResolvedBy,
    Sentiment,
    Ticket,
    TicketCategory,
    TicketEvent,
    TicketPriority,
    TicketStatus,
    User,
)
from app.security.gate import SecurityGate
from app.services import knowledge
from app.services.users import create_user

ARTICLES = Path(__file__).parents[2] / "demo_knowledge"
MONTHS = 6
_SEED = 20_260
_HISTORY_DOMAIN = "history.example.com"

_ORDER_TICKETS = [
    ("Refund for a duplicate charge", "ORD-90001", TicketCategory.BILLING),
    ("Cancel my order before it ships", "ORD-90002", TicketCategory.OTHER),
    ("Refund for a damaged desk lamp", "ORD-90003", TicketCategory.BILLING),
]
_EXTRA_AGENTS = ["Priya Raman", "Marcus Bell", "Elena Costa"]
_FIRST = "Ava Noah Mia Liam Zoe Omar Ines Kenji Lucia Tariq Freya Diego Hana Felix Amara".split()
_LAST = "Hart Okafor Lind Mehta Silva Novak Reyes Tanaka Weber Diallo Quinn Rossi".split()
_COMPANIES = ["Northwind Labs", "Bluefern Studio", "Cobalt Freight", "Juniper Health", None, None]

# category -> (share of tickets, chance AI handles it, [(subject, message, reply)])
_TOPICS = {
    TicketCategory.BILLING: (
        0.30,
        0.45,
        [
            (
                "Charged twice this month",
                "I can see two charges on my card for the same plan.",
                "I found both charges. The second is a pending hold that your bank will release.",
            ),
            (
                "Invoice is missing our tax number",
                "Our finance team needs the tax number shown on the invoice.",
                "You can add it under billing settings, then download the invoice again.",
            ),
            (
                "Question about plan renewal",
                "When will my plan renew, and what will it cost?",
                "Your renewal date and price are shown on the plan page.",
            ),
        ],
    ),
    TicketCategory.TECHNICAL: (
        0.32,
        0.35,
        [
            (
                "Export stops halfway",
                "The export stops at about half and shows an error.",
                "Please try a shorter date range while we look into the larger export.",
            ),
            (
                "App is slow since the update",
                "Pages take ten seconds to load since yesterday.",
                "Thanks for the details. We are checking the servers for your region.",
            ),
            (
                "Notifications not arriving",
                "I no longer get email notifications.",
                "Please check the notification settings and your spam folder first.",
            ),
        ],
    ),
    TicketCategory.ACCOUNT: (
        0.18,
        0.60,
        [
            (
                "Cannot sign in",
                "My password reset link says it has expired.",
                "Reset links last one hour. Please request a new one and use it right away.",
            ),
            (
                "Change the account owner",
                "Our manager left and we need a new account owner.",
                "The current owner can transfer ownership in the team settings.",
            ),
        ],
    ),
    TicketCategory.FEATURE_REQUEST: (
        0.12,
        0.25,
        [
            (
                "Dark mode for the mobile app",
                "It would be great to have a dark mode on mobile.",
                "Thank you, I have passed this on to the product team.",
            ),
            (
                "Schedule reports by email",
                "Can weekly reports be emailed automatically?",
                "That is not available yet. I have recorded your request.",
            ),
        ],
    ),
    TicketCategory.OTHER: (
        0.08,
        0.50,
        [
            (
                "Opening hours over the holidays",
                "Are you open during the holidays?",
                "Our support page lists the holiday hours.",
            ),
        ],
    ),
}


def create_users(db: Session) -> list[tuple[str, str, str]]:
    """One user per role. Returns (role, email, password) for those created now."""
    created = []
    for role in RoleName:
        email = f"demo.{role.value}@example.com"
        if db.scalar(select(exists().where(User.email == email))):
            continue
        password = secrets.token_urlsafe(12)
        name = f"Demo {role.value.title()}"
        create_user(db, email=email, full_name=name, password=password, role=role, is_demo=True)
        created.append((role.value, email, password))
    return created


def create_order_tickets(db: Session) -> list[Ticket]:
    if db.scalar(select(exists().where(Customer.email == DEMO_CUSTOMER_EMAIL))):
        return []
    customer = Customer(name="Demo Customer", email=DEMO_CUSTOMER_EMAIL, is_demo=True)
    tickets = [
        Ticket(customer=customer, subject=s, order_reference=o, category=c.value, is_demo=True)
        for s, o, c in _ORDER_TICKETS
    ]
    db.add_all(tickets)
    db.commit()
    return tickets


def create_articles(db: Session, index: KnowledgeIndex, gate: SecurityGate) -> list[str]:
    """Add the invented help articles that are missing. Returns their titles."""
    manager = db.scalars(select(User).where(User.email == "demo.manager@example.com")).one()
    added = []
    for path in sorted(ARTICLES.glob("*.md")):
        data = path.read_bytes()
        title = data.decode().partition("\n")[0].lstrip("# ")
        try:
            document = knowledge.add_document(db, manager, path.name, data, title, is_demo=True)
        except Conflict:
            continue
        knowledge.process(db, index, gate, document.id, data)
        db.refresh(document)
        if document.status != DocumentStatus.READY:
            raise ValueError(f"{path.name}: {document.status_reason}")
        added.append(title)
    return added


def create_history(db: Session, now: datetime | None = None) -> int:
    """Invent past tickets with conversations. Returns how many, or 0 if already there."""
    if db.scalar(select(exists().where(Customer.email.endswith(f"@{_HISTORY_DOMAIN}")))):
        return 0
    now = now or utcnow()
    rng = random.Random(_SEED)  # noqa: S311 - repeatable demo data, not a secret
    start = now - timedelta(days=30 * MONTHS)

    agents = [db.scalars(select(User).where(User.email == "demo.agent@example.com")).one()]
    for name in _EXTRA_AGENTS:
        # Nobody signs in as these; the password is random and thrown away.
        agents.append(
            create_user(
                db,
                email=f"{name.lower().replace(' ', '.')}@{_HISTORY_DOMAIN}",
                full_name=name,
                password=secrets.token_urlsafe(24),
                role=RoleName.AGENT,
                is_demo=True,
            )
        )
    customers = [
        Customer(
            name=f"{first} {last}",
            email=f"{first}.{last}@{_HISTORY_DOMAIN}".lower(),
            company=rng.choice(_COMPANIES),
            is_demo=True,
            created_at=start - timedelta(days=rng.randint(1, 300)),
        )
        for first, last in rng.sample([(f, s) for f in _FIRST for s in _LAST], 60)
    ]
    db.add_all(customers)

    # Volume grows from month to month.
    times = sorted(
        start + timedelta(days=30 * month, minutes=rng.randint(0, 30 * 24 * 60 - 1))
        for month in range(MONTHS)
        for _ in range(50 + 9 * month)
    )
    for created_at in times:
        progress = (created_at - start) / (now - start)
        _add_ticket(db, rng, now, created_at, progress, rng.choice(customers), agents)
        db.flush()  # Insert in time order, so ticket numbers follow it too.
    db.commit()
    return len(times)


def _add_ticket(
    db: Session,
    rng: random.Random,
    now: datetime,
    created_at: datetime,
    progress: float,
    customer: Customer,
    agents: list[User],
) -> None:
    category = rng.choices(list(_TOPICS), [t[0] for t in _TOPICS.values()])[0]
    _, ai_chance, texts = _TOPICS[category]
    subject, question, answer = rng.choice(texts)
    priority = rng.choices(list(TicketPriority), [25, 45, 22, 8])[0]
    sentiment = rng.choices(list(Sentiment), [20, 50, 30])[0]
    by_ai = priority != TicketPriority.URGENT and rng.random() < ai_chance * (0.7 + 0.6 * progress)
    agent = None if by_ai else rng.choice(agents)

    # Time to first reply, then to resolution, in minutes.
    reply = rng.uniform(0.2, 2) if by_ai else min(rng.lognormvariate(4.0, 0.8), 1500)
    work = rng.uniform(3, 45) if by_ai else min(rng.lognormvariate(6.6, 0.9), 14_000)
    first_response_at = created_at + timedelta(minutes=reply)
    resolved_at = first_response_at + timedelta(minutes=work)

    escalated = not by_ai and rng.random() < 0.08
    unresolved = rng.random() < 0.03 or resolved_at > now
    if first_response_at > now:
        status, first_response_at = TicketStatus.OPEN, None
    elif unresolved:
        waiting = [TicketStatus.IN_PROGRESS, TicketStatus.WAITING_ON_CUSTOMER]
        status = TicketStatus.ESCALATED if escalated else rng.choice(waiting)
    else:
        status = TicketStatus.RESOLVED
    resolved = status is TicketStatus.RESOLVED

    csat = None
    if resolved and rng.random() < 0.55:
        weights = [6, 10, 20, 36, 28] if sentiment is Sentiment.NEGATIVE else [2, 4, 12, 38, 44]
        csat = rng.choices([1, 2, 3, 4, 5], weights)[0]
    if by_ai:
        involvement = AIInvolvement.HANDLED
    else:
        involvement = rng.choices([AIInvolvement.ASSISTED, AIInvolvement.NONE], [55, 45])[0]
    kind = ResolvedBy.AI if by_ai else ResolvedBy.HUMAN

    ticket = Ticket(
        customer=customer,
        subject=subject,
        description=question,
        is_demo=True,
        category=category.value,
        priority=priority.value,
        status=status.value,
        sentiment=sentiment.value,
        channel=rng.choices(list(Channel), [30, 35, 30, 5])[0].value,
        ai_involvement=involvement.value,
        assignee=agent if first_response_at else None,
        created_at=created_at,
        updated_at=resolved_at if resolved else first_response_at or created_at,
        first_response_at=first_response_at,
        resolved_at=resolved_at if resolved else None,
        resolved_by=kind.value if resolved else None,
        csat_score=csat,
    )
    db.add(ticket)
    db.flush()

    actor = (
        {"actor_kind": ActorKind.AI.value}
        if by_ai
        else {"actor_kind": ActorKind.USER.value, "actor_id": agent.id}
    )
    history = [(created_at, "created", {"actor_kind": ActorKind.SYSTEM.value})]
    if first_response_at:
        history.append((first_response_at, "first_response", actor))
        if escalated:
            history.append((first_response_at + timedelta(seconds=30), "escalated", actor))
    if resolved:
        history.append((resolved_at, "resolved", actor))
    db.add_all(
        TicketEvent(ticket_id=ticket.id, occurred_at=at, event=event, detail={}, **who)
        for at, event, who in history
    )

    conversation = Conversation(
        customer=customer,
        ticket_id=ticket.id,
        is_demo=True,
        channel=ticket.channel,
        handled_by=kind.value,
        created_at=created_at,
        ended_at=ticket.resolved_at,
    )
    conversation.messages.append(
        Message(
            sender=MessageSender.CUSTOMER.value,
            body=question,
            sentiment=sentiment.value,
            intent=category.value,
            created_at=created_at,
        )
    )
    if first_response_at:
        conversation.messages.append(
            Message(
                sender=(MessageSender.AI if by_ai else MessageSender.AGENT).value,
                author_id=None if by_ai else agent.id,
                body=answer,
                created_at=first_response_at,
            )
        )
    db.add(conversation)
