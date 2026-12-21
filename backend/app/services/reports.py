"""Tabular reports, shown on screen or exported as CSV."""

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.security import utcnow
from app.models import ResolvedBy, Ticket
from app.services.analytics import DataSet, Range, Window, _in, _minutes, _share, window_for

MAX_ROWS = 10_000

Cell = str | int | float | None


class ReportKind(StrEnum):
    TICKETS = "tickets"
    SATISFACTION = "satisfaction"
    AI = "ai"
    RESOLUTION = "resolution"


@dataclass(frozen=True)
class Report:
    columns: list[str]
    rows: list[list[Cell]]
    truncated: bool = False


def _bucket(window: Window, column):
    return func.date_trunc(window.bucket, func.timezone("UTC", column))


def _tickets(db: Session, demo: bool, window: Window) -> Report:
    query = (
        _in(select(Ticket).where(Ticket.is_demo == demo), Ticket.created_at, window)
        .options(joinedload(Ticket.customer), joinedload(Ticket.assignee))
        .order_by(Ticket.created_at.desc())
        .limit(MAX_ROWS + 1)
    )
    found = list(db.scalars(query))
    rows: list[list[Cell]] = [
        [
            t.reference,
            t.created_at.strftime("%Y-%m-%d %H:%M"),
            t.customer.name,
            t.subject,
            t.category,
            t.priority,
            t.status,
            t.assignee.full_name if t.assignee else None,
            t.ai_involvement,
            _minutes(t.first_response_at - t.created_at) if t.first_response_at else None,
            _minutes(t.resolved_at - t.created_at) if t.resolved_at else None,
            t.csat_score,
        ]
        for t in found[:MAX_ROWS]
    ]
    columns = [
        "Ticket",
        "Created (UTC)",
        "Customer",
        "Subject",
        "Category",
        "Priority",
        "Status",
        "Assignee",
        "AI involvement",
        "First reply (minutes)",
        "Resolved in (minutes)",
        "Rating",
    ]
    return Report(columns, rows, truncated=len(found) > MAX_ROWS)


def _satisfaction(db: Session, demo: bool, window: Window) -> Report:
    bucket, rated = _bucket(window, Ticket.resolved_at), func.count(Ticket.csat_score)
    query = (
        select(
            bucket,
            func.count(),
            rated,
            rated.filter(Ticket.csat_score >= 4),
            func.avg(Ticket.csat_score),
        )
        .where(Ticket.is_demo == demo)
        .group_by(bucket)
        .order_by(bucket)
    )
    rows = [
        [
            start.date().isoformat(),
            resolved,
            ratings,
            _share(good, ratings),
            round(float(average), 2) if average is not None else None,
        ]
        for start, resolved, ratings, good, average in db.execute(
            _in(query, Ticket.resolved_at, window)
        )
    ]
    columns = ["Period start", "Resolved", "Ratings", "Good ratings (%)", "Average rating"]
    return Report(columns, rows)


def _ai(db: Session, demo: bool, window: Window) -> Report:
    bucket, total = _bucket(window, Ticket.resolved_at), func.count()
    ai = Ticket.resolved_by == ResolvedBy.AI
    rated = func.count(Ticket.csat_score)
    query = (
        select(
            bucket,
            total,
            total.filter(ai),
            rated.filter(ai),
            rated.filter(ai, Ticket.csat_score >= 4),
        )
        .where(Ticket.is_demo == demo)
        .group_by(bucket)
        .order_by(bucket)
    )
    rows = [
        [start.date().isoformat(), resolved, by_ai, _share(by_ai, resolved), _share(good, rated_)]
        for start, resolved, by_ai, rated_, good in db.execute(
            _in(query, Ticket.resolved_at, window)
        )
    ]
    columns = ["Period start", "Resolved", "Resolved by AI", "AI share (%)", "AI good ratings (%)"]
    return Report(columns, rows)


def _resolution(db: Session, demo: bool, window: Window) -> Report:
    total = func.count()
    spent = Ticket.resolved_at - Ticket.created_at
    query = (
        select(
            Ticket.category,
            total,
            func.count(Ticket.resolved_at),
            func.percentile_cont(0.5).within_group(spent),
        )
        .where(Ticket.is_demo == demo)
        .group_by(Ticket.category)
        .order_by(total.desc(), Ticket.category)
    )
    rows = [
        [
            category,
            opened,
            resolved,
            _share(resolved, opened),
            round(median.total_seconds() / 3600, 1) if median is not None else None,
        ]
        for category, opened, resolved, median in db.execute(_in(query, Ticket.created_at, window))
    ]
    columns = ["Category", "Opened", "Resolved", "Resolved (%)", "Median time to resolve (hours)"]
    return Report(columns, rows)


_BUILDERS: dict[ReportKind, Callable[[Session, bool, Window], Report]] = {
    ReportKind.TICKETS: _tickets,
    ReportKind.SATISFACTION: _satisfaction,
    ReportKind.AI: _ai,
    ReportKind.RESOLUTION: _resolution,
}


def build(db: Session, kind: ReportKind, dataset: DataSet, range_: Range) -> Report:
    return _BUILDERS[kind](db, dataset is DataSet.DEMO, window_for(range_, utcnow()))


def _safe_cell(value: Cell) -> Cell:
    """Spreadsheets run text starting with these characters as a formula, and customers choose
    their own names and subjects. A leading apostrophe makes it plain text."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return value


def to_csv(report: Report, dataset: DataSet) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    # Repeated on every row, so the label survives sorting, filtering and copying.
    writer.writerow([*report.columns, "Data"])
    label = "DEMO - invented" if dataset is DataSet.DEMO else "live"
    for row in report.rows:
        writer.writerow([*("" if c is None else _safe_cell(c) for c in row), label])
    return out.getvalue()
