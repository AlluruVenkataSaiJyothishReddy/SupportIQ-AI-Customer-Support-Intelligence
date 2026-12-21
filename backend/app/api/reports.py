from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.api.deps import DbSession, require_any
from app.core.permissions import Permission
from app.models import User
from app.services import audit, reports
from app.services.analytics import DataSet, Range, default_dataset
from app.services.reports import ReportKind

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])
PREVIEW_ROWS = 100


class ReportOut(BaseModel):
    dataset: str
    columns: list[str]
    rows: list[list[str | int | float | None]]
    total: int


@router.get("/{kind}", response_model=ReportOut)
def get_report(
    kind: ReportKind,
    db: DbSession,
    user: Annotated[User, Depends(require_any(Permission.REPORTS_READ))],
    dataset: DataSet | None = None,
    range: Range = Range.MONTHS_6,  # noqa: A002 - the public query parameter name
    format: Literal["json", "csv"] = "json",  # noqa: A002
):
    """The first 100 rows as JSON, or everything (up to 10,000 rows) as a CSV file."""
    dataset = dataset or default_dataset(db)
    report = reports.build(db, kind, dataset, range)
    if format == "json":
        return ReportOut(
            dataset=dataset.value,
            columns=report.columns,
            rows=report.rows[:PREVIEW_ROWS],
            total=len(report.rows),
        )
    audit.record(
        db,
        "report.export",
        "success",
        actor_id=user.id,
        target_type="report",
        target_id=kind.value,
        dataset=dataset.value,
        range=range.value,
        rows=len(report.rows),
        truncated=report.truncated,
    )
    db.commit()
    name = f"supportiq-{kind.value}-{range.value}-{dataset.value}.csv"
    return Response(
        # The mark at the start makes Excel read accented letters correctly.
        "\ufeff" + reports.to_csv(report, dataset),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Truncated": str(report.truncated).lower(),
        },
    )
