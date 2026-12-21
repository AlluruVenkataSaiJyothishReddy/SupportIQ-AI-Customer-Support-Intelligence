from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession, require_any
from app.core.permissions import Permission
from app.models import User
from app.schemas.analytics import Overview
from app.schemas.tickets import TicketPage, TicketSummary
from app.services import analytics, tickets
from app.services.analytics import DataSet, Range

router = APIRouter(prefix="/api/v1", tags=["dashboard"])


@router.get("/analytics/overview")
def overview(
    db: DbSession,
    user: Annotated[User, Depends(require_any(Permission.ANALYTICS_READ))],
    dataset: DataSet | None = None,
    range: Range = Range.MONTHS_6,  # noqa: A002 - the public query parameter name
) -> Overview:
    """Named agent results need the `analytics.agents` permission; others see team totals."""
    return analytics.overview(db, dataset, range, Permission.ANALYTICS_AGENTS in user.permissions)


@router.get("/tickets", dependencies=[Depends(require_any(Permission.TICKETS_READ))])
def list_tickets(
    db: DbSession,
    dataset: DataSet | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TicketPage:
    used, total, items = tickets.list_tickets(db, dataset, limit, offset)
    return TicketPage(
        dataset=used.value, total=total, items=[TicketSummary.model_validate(t) for t in items]
    )
