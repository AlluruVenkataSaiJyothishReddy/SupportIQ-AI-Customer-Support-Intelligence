from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import DbSession, require_any
from app.core.permissions import Permission
from app.models import User
from app.schemas.analytics import AgentReport, Overview, SentimentReport
from app.services import analytics
from app.services.analytics import DataSet, Range

router = APIRouter(prefix="/api/v1", tags=["dashboard"])
READ = [Depends(require_any(Permission.ANALYTICS_READ))]


@router.get("/analytics/overview")
def overview(
    db: DbSession,
    user: Annotated[User, Depends(require_any(Permission.ANALYTICS_READ))],
    dataset: DataSet | None = None,
    range: Range = Range.MONTHS_6,  # noqa: A002 - the public query parameter name
) -> Overview:
    """Named agent results need the `analytics.agents` permission; others see team totals."""
    return analytics.overview(db, dataset, range, Permission.ANALYTICS_AGENTS in user.permissions)


@router.get("/analytics/sentiment", dependencies=READ)
def sentiment(
    db: DbSession,
    dataset: DataSet | None = None,
    range: Range = Range.MONTHS_6,  # noqa: A002
) -> SentimentReport:
    return analytics.sentiment(db, dataset, range)


@router.get("/analytics/agents")
def agents(
    db: DbSession,
    user: Annotated[User, Depends(require_any(Permission.ANALYTICS_READ))],
    dataset: DataSet | None = None,
    range: Range = Range.MONTHS_6,  # noqa: A002
) -> AgentReport:
    """Named agent results need the `analytics.agents` permission; others see team totals."""
    return analytics.agent_report(
        db, dataset, range, Permission.ANALYTICS_AGENTS in user.permissions
    )


@router.get("/datasets", dependencies=READ)
def datasets(db: DbSession) -> dict[str, DataSet]:
    """Which data to show until the user chooses: live as soon as any exists."""
    return {"default": analytics.default_dataset(db)}
