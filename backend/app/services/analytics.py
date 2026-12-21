"""Dashboard figures, always calculated from tickets and conversations.

Demo and live data are never combined: every query covers one or the other. A figure with
nothing to measure is None, not zero.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

from sqlalchemy import Select, exists, func, select
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models import (
    AIInvolvement,
    Conversation,
    Customer,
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
from app.schemas.analytics import (
    AgentReport,
    AgentRow,
    CategoryCount,
    CategorySentiment,
    ConversationPoint,
    HealthScore,
    Metric,
    Overview,
    Period,
    RiskCustomer,
    SentimentPoint,
    SentimentReport,
)

# Published in the API response and in docs/analytics.md, so the score is never a black box.
HEALTH_WEIGHTS = {"satisfaction": 0.5, "sentiment": 0.3, "no_escalation": 0.2}
TOP_AGENTS = 3
# Below this, a change against the period before is mostly chance, so none is given.
MIN_COMPARISON_SAMPLE = 20
RISK_CUSTOMERS = 10

# For tickets that are still open.
AT_RISK = (
    (Ticket.sentiment == Sentiment.NEGATIVE)
    | (Ticket.priority == TicketPriority.URGENT)
    | (Ticket.status == TicketStatus.ESCALATED)
)


class DataSet(StrEnum):
    LIVE = "live"
    DEMO = "demo"


class Range(StrEnum):
    DAYS_30 = "30d"
    WEEKS_13 = "13w"
    MONTHS_6 = "6m"
    MONTHS_12 = "12m"


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime
    bucket: str  # "day", "week" or "month"

    @property
    def previous(self) -> "Window":
        return Window(self.start - (self.end - self.start), self.start, self.bucket)


def window_for(range_: Range, now: datetime) -> Window:
    """Start on a whole day, week or month (UTC), so only the last point is incomplete."""
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if range_ is Range.DAYS_30:
        return Window(today - timedelta(days=29), now, "day")
    if range_ is Range.WEEKS_13:
        monday = today - timedelta(days=today.weekday())
        return Window(monday - timedelta(weeks=12), now, "week")
    months = 6 if range_ is Range.MONTHS_6 else 12
    index = today.year * 12 + today.month - months  # first month to include, counted from 0
    return Window(today.replace(year=index // 12, month=index % 12 + 1, day=1), now, "month")


def default_dataset(db: Session) -> DataSet:
    """Live as soon as any live ticket exists; demo until then."""
    has_live = db.scalar(select(exists().where(Ticket.is_demo.is_(False))))
    return DataSet.LIVE if has_live else DataSet.DEMO


def _share(part: int | None, whole: int | None) -> float | None:
    return round(100 * (part or 0) / whole, 1) if whole else None


def _minutes(value: timedelta | None) -> float | None:
    return round(value.total_seconds() / 60, 1) if value is not None else None


def _in(query: Select, column, window: Window) -> Select:
    return query.where(column >= window.start, column < window.end)


def _satisfaction(db: Session, demo: bool, window: Window) -> tuple[float | None, int]:
    """Share of ratings that are 4 or 5."""
    rated = func.count(Ticket.csat_score)
    happy = rated.filter(Ticket.csat_score >= 4)
    query = _in(select(happy, rated).where(Ticket.is_demo == demo), Ticket.resolved_at, window)
    good, total = db.execute(query).one()
    return _share(good, total), total


def _ai_resolution(db: Session, demo: bool, window: Window) -> tuple[float | None, int]:
    total = func.count()
    by_ai = total.filter(Ticket.resolved_by == ResolvedBy.AI)
    query = _in(select(by_ai, total).where(Ticket.is_demo == demo), Ticket.resolved_at, window)
    ai, resolved = db.execute(query).one()
    return _share(ai, resolved), resolved


def _first_reply(db: Session, demo: bool, window: Window) -> tuple[float | None, int]:
    """Average minutes from a ticket opening to its first reply."""
    wait = Ticket.first_response_at - Ticket.created_at
    query = select(func.avg(wait), func.count(Ticket.first_response_at))
    average, answered = db.execute(
        _in(query.where(Ticket.is_demo == demo), Ticket.created_at, window)
    ).one()
    return _minutes(average), answered


def _metric(measure, db: Session, demo: bool, window: Window) -> Metric:
    value, sample = measure(db, demo, window)
    before, earlier_sample = measure(db, demo, window.previous)
    change = None
    if value is not None and min(sample, earlier_sample) >= MIN_COMPARISON_SAMPLE:
        change = round(value - before, 1)
    return Metric(value=value, change=change, sample=sample)


def _health(db: Session, demo: bool, window: Window, satisfaction: float | None) -> HealthScore:
    total = func.count()
    escalated = (
        select(TicketEvent.id)
        .where(TicketEvent.ticket_id == Ticket.id, TicketEvent.event == "escalated")
        .exists()
    )
    opened, assessed, negative, escalations = db.execute(
        _in(
            select(
                total,
                func.count(Ticket.sentiment),
                total.filter(Ticket.sentiment == Sentiment.NEGATIVE),
                total.filter(escalated),
            ).where(Ticket.is_demo == demo),
            Ticket.created_at,
            window,
        )
    ).one()
    parts = {
        "satisfaction": satisfaction,
        "sentiment": _share(assessed - negative, assessed),
        "no_escalation": _share(opened - escalations, opened),
    }
    score = None
    if all(value is not None for value in parts.values()):
        score = round(10 * sum(HEALTH_WEIGHTS[name] * value for name, value in parts.items()))

    unresolved = Ticket.status != TicketStatus.RESOLVED
    open_now, risky = db.execute(
        select(total, total.filter(AT_RISK)).where(Ticket.is_demo == demo, unresolved)
    ).one()
    return HealthScore(
        score=score, parts=parts, weights=HEALTH_WEIGHTS, open_tickets=open_now, at_risk=risky
    )


def _bucket_starts(window: Window) -> list[date]:
    starts, day = [], window.start.date()
    while day <= window.end.date():
        starts.append(day)
        if window.bucket == "month":
            day = (day + timedelta(days=32)).replace(day=1)
        else:
            day += timedelta(days=7 if window.bucket == "week" else 1)
    return starts


def _conversations(db: Session, demo: bool, window: Window) -> list[ConversationPoint]:
    moment = func.timezone("UTC", Conversation.created_at)
    bucket = func.date_trunc(window.bucket, moment)
    total = func.count()
    rows = db.execute(
        _in(
            select(bucket, total.filter(Conversation.handled_by == ResolvedBy.AI), total)
            .where(Conversation.is_demo == demo)
            .group_by(bucket),
            Conversation.created_at,
            window,
        )
    )
    found = {when.date(): (ai, count - ai) for when, ai, count in rows}

    # A quiet period is a real zero.
    return [
        ConversationPoint(start=day, ai=ai, human=human)
        for day in _bucket_starts(window)
        for ai, human in [found.get(day, (0, 0))]
    ]


def _categories(db: Session, demo: bool, window: Window) -> list[CategoryCount]:
    counts = dict(
        db.execute(
            _in(
                select(Ticket.category, func.count())
                .where(Ticket.is_demo == demo)
                .group_by(Ticket.category),
                Ticket.created_at,
                window,
            )
        ).all()
    )
    return [CategoryCount(category=c.value, count=counts.get(c.value, 0)) for c in TicketCategory]


def _performance(
    db: Session, demo: bool, window: Window, show_names: bool, limit: int | None
) -> tuple[AgentRow, AgentRow, list[AgentRow]]:
    """Results for tickets opened in the window: AI, the whole team, and the busiest agents."""
    total = func.count()
    measures = (
        total,
        total.filter(Ticket.status == TicketStatus.RESOLVED),
        func.avg(Ticket.first_response_at - Ticket.created_at),
        func.count(Ticket.csat_score).filter(Ticket.csat_score >= 4),
        func.count(Ticket.csat_score),
    )

    def row(name: str, values) -> AgentRow:
        handled, resolved, reply, happy, rated = values
        return AgentRow(
            name=name,
            handled=handled,
            resolved=resolved,
            resolution_rate=_share(resolved, handled),
            first_reply_minutes=_minutes(reply),
            satisfaction=_share(happy, rated),
        )

    base = _in(select(*measures).where(Ticket.is_demo == demo), Ticket.created_at, window)
    ai = row(
        "AI assistant",
        db.execute(base.where(Ticket.ai_involvement == AIInvolvement.HANDLED)).one(),
    )
    # Tickets AI passed on to a person are the person's work, so follow who is assigned.
    human = base.where(
        Ticket.assignee_id.is_not(None), Ticket.ai_involvement != AIInvolvement.HANDLED
    )
    team = row("All agents", db.execute(human).one())
    if not show_names:
        return ai, team, []
    rows = db.execute(
        human.add_columns(User.full_name)
        .join(User, User.id == Ticket.assignee_id)
        .group_by(User.id, User.full_name)
        .order_by(total.desc(), User.full_name)
        .limit(limit)
    )
    return ai, team, [row(r[-1], r[:-1]) for r in rows]


def overview(
    db: Session, dataset: DataSet | None, range_: Range, show_agent_names: bool
) -> Overview:
    dataset = dataset or default_dataset(db)
    demo = dataset is DataSet.DEMO
    window = window_for(range_, utcnow())
    satisfaction = _metric(_satisfaction, db, demo, window)
    urgent = func.count().filter(Ticket.priority.in_([TicketPriority.HIGH, TicketPriority.URGENT]))
    backlog, backlog_urgent = db.execute(
        select(func.count(), urgent).where(
            Ticket.is_demo == demo, Ticket.status != TicketStatus.RESOLVED
        )
    ).one()
    ai, team, agents = _performance(db, demo, window, show_agent_names, TOP_AGENTS)
    return Overview(
        dataset=dataset.value,
        period=Period(start=window.start, end=window.end, bucket=window.bucket),
        satisfaction=satisfaction,
        ai_resolution=_metric(_ai_resolution, db, demo, window),
        first_reply_minutes=_metric(_first_reply, db, demo, window),
        backlog=backlog,
        backlog_high_priority=backlog_urgent,
        health=_health(db, demo, window, satisfaction.value),
        conversations=_conversations(db, demo, window),
        categories=_categories(db, demo, window),
        ai=ai,
        team=team,
        agents=agents,
        agent_names_visible=show_agent_names,
    )


def agent_report(
    db: Session, dataset: DataSet | None, range_: Range, show_agent_names: bool
) -> AgentReport:
    dataset = dataset or default_dataset(db)
    window = window_for(range_, utcnow())
    ai, team, agents = _performance(
        db, dataset is DataSet.DEMO, window, show_agent_names, limit=None
    )
    return AgentReport(
        dataset=dataset.value,
        ai=ai,
        team=team,
        agents=agents,
        agent_names_visible=show_agent_names,
    )


def sentiment(db: Session, dataset: DataSet | None, range_: Range) -> SentimentReport:
    dataset = dataset or default_dataset(db)
    demo = dataset is DataSet.DEMO
    window = window_for(range_, utcnow())
    total = func.count()
    moods = [total.filter(Ticket.sentiment == s) for s in ("positive", "neutral", "negative")]

    def grouped(column):
        query = select(column, *moods).where(Ticket.is_demo == demo).group_by(column)
        return {row[0]: row[1:] for row in db.execute(_in(query, Ticket.created_at, window))}

    def named(values) -> dict[str, int]:
        return dict(zip(("positive", "neutral", "negative"), values, strict=True))

    bucket = func.date_trunc(window.bucket, func.timezone("UTC", Ticket.created_at))
    by_time = {start.date(): values for start, values in grouped(bucket).items()}
    by_category = grouped(Ticket.category)
    opened, assessed = db.execute(
        _in(
            select(total, func.count(Ticket.sentiment)).where(Ticket.is_demo == demo),
            Ticket.created_at,
            window,
        )
    ).one()

    intents = db.execute(
        _in(
            select(Message.intent, total)
            .join(Message.conversation)
            .where(
                Conversation.is_demo == demo,
                Message.sender == MessageSender.CUSTOMER,
                Message.intent.is_not(None),
            )
            .group_by(Message.intent)
            .order_by(total.desc(), Message.intent)
            .limit(10),
            Message.created_at,
            window,
        )
    )

    # Customers with an open ticket at risk now, whenever it was opened.
    still_open = Ticket.status != TicketStatus.RESOLVED
    risky = total.filter(still_open, AT_RISK)
    negative = total.filter(Ticket.sentiment == Sentiment.NEGATIVE)
    urgent = total.filter(still_open, Ticket.priority == TicketPriority.URGENT)
    escalated = total.filter(Ticket.status == TicketStatus.ESCALATED)
    customers = db.execute(
        select(
            Customer.id,
            Customer.name,
            Customer.company,
            total.filter(still_open).label("open_tickets"),
            negative.label("negative_tickets"),
            urgent.label("urgent_open"),
            escalated.label("escalated_open"),
        )
        .join(Ticket, Ticket.customer_id == Customer.id)
        .where(Customer.is_demo == demo)
        .group_by(Customer.id)
        .having(risky > 0)
        .order_by(escalated.desc(), urgent.desc(), negative.desc(), Customer.name)
        .limit(RISK_CUSTOMERS)
    ).mappings()

    return SentimentReport(
        dataset=dataset.value,
        period=Period(start=window.start, end=window.end, bucket=window.bucket),
        assessed=assessed,
        not_assessed=opened - assessed,
        points=[
            SentimentPoint(start=day, **named(by_time.get(day, (0, 0, 0))))
            for day in _bucket_starts(window)
        ],
        categories=[
            CategorySentiment(category=c.value, **named(by_category.get(c.value, (0, 0, 0))))
            for c in TicketCategory
        ],
        intents=[CategoryCount(category=intent, count=n) for intent, n in intents],
        risk_customers=[RiskCustomer(**row) for row in customers],
    )
