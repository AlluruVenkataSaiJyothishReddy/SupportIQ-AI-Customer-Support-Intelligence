import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Adapter, AppSettings, DbSession, require_any
from app.core.config import OperationsMode
from app.core.permissions import Permission
from app.models import BusinessOperation, OperationStatus, User
from app.schemas.operations import ManualResolution, OperationDetail, OrderOut
from app.services import operations

router = APIRouter(prefix="/api/v1", tags=["operations"])

Resolver = Annotated[User, Depends(require_any(Permission.OPERATIONS_RESOLVE))]


@router.get(
    "/tickets/{ticket_id}/order", dependencies=[Depends(require_any(Permission.ORDERS_READ))]
)
def ticket_order(ticket_id: uuid.UUID, db: DbSession, adapter: Adapter) -> OrderOut:
    order = operations.get_ticket_order(db, ticket_id, adapter)
    return OrderOut(
        mode=adapter.mode.value,
        is_real=adapter.mode is OperationsMode.PRODUCTION,
        reference=order.reference,
        status=order.status,
        total=order.total,
        refundable=order.refundable,
        currency=order.currency,
        can_cancel=order.can_cancel,
    )


@router.get(
    "/operations",
    response_model=list[OperationDetail],
    dependencies=[Depends(require_any(Permission.APPROVALS_READ_ALL))],
)
def list_operations(
    db: DbSession,
    status: OperationStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[BusinessOperation]:
    return operations.list_operations(db, status, limit, offset)


@router.post("/operations/{operation_id}/check", response_model=OperationDetail)
def check(
    operation_id: uuid.UUID, db: DbSession, user: Resolver, adapter: Adapter, settings: AppSettings
) -> BusinessOperation:
    """Ask the provider what happened to an `unknown` or interrupted operation."""
    return operations.check_with_provider(db, user, operation_id, adapter, settings)


@router.post("/operations/{operation_id}/resolve", response_model=OperationDetail)
def resolve(
    operation_id: uuid.UUID,
    body: ManualResolution,
    db: DbSession,
    user: Resolver,
    settings: AppSettings,
) -> BusinessOperation:
    """Record the outcome by hand, with evidence, when the provider cannot be asked."""
    return operations.resolve_manually(
        db, user, operation_id, body.outcome, body.evidence, settings
    )
