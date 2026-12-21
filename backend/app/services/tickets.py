from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Ticket
from app.services.analytics import DataSet, default_dataset


def list_tickets(
    db: Session, dataset: DataSet | None, limit: int, offset: int
) -> tuple[DataSet, int, list[Ticket]]:
    dataset = dataset or default_dataset(db)
    chosen = Ticket.is_demo == (dataset is DataSet.DEMO)
    total = db.scalar(select(func.count()).select_from(Ticket).where(chosen))
    items = db.scalars(
        select(Ticket)
        .where(chosen)
        .options(joinedload(Ticket.customer))
        .order_by(Ticket.created_at.desc(), Ticket.number.desc())
        .limit(limit)
        .offset(offset)
    )
    return dataset, total, list(items)
