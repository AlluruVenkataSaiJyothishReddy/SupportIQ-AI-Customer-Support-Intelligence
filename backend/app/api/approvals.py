import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Adapter, AppSettings, DbSession, require_any
from app.core.permissions import Permission
from app.models import ApprovalRequest, ApprovalStatus, User
from app.schemas.approvals import ApprovalCreate, ApprovalDecision, ApprovalOut
from app.services import approvals

router = APIRouter(prefix="/api/v1/approvals", tags=["approvals"])

Requester = Annotated[User, Depends(require_any(Permission.APPROVALS_REQUEST))]
Reader = Annotated[
    User, Depends(require_any(Permission.APPROVALS_READ_OWN, Permission.APPROVALS_READ_ALL))
]
# A first gate only; the service then checks the permission for the specific action.
Reviewer = Annotated[
    User, Depends(require_any(Permission.DECIDE_REFUND, Permission.DECIDE_CANCEL_ORDER))
]


@router.post("", status_code=201, response_model=ApprovalOut)
def create(
    body: ApprovalCreate, db: DbSession, user: Requester, adapter: Adapter, settings: AppSettings
) -> ApprovalRequest:
    return approvals.create_request(db, user, body.ticket_id, body.request, adapter, settings)


@router.get("", response_model=list[ApprovalOut])
def list_all(
    db: DbSession,
    user: Reader,
    status: ApprovalStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ApprovalRequest]:
    return approvals.list_requests(db, user, status, limit, offset)


@router.get("/{approval_id}", response_model=ApprovalOut)
def get(approval_id: uuid.UUID, db: DbSession, user: Reader) -> ApprovalRequest:
    return approvals.get_request(db, user, approval_id)


@router.post("/{approval_id}/decision", response_model=ApprovalOut)
def decide(
    approval_id: uuid.UUID,
    body: ApprovalDecision,
    db: DbSession,
    user: Reviewer,
    adapter: Adapter,
    settings: AppSettings,
) -> ApprovalRequest:
    """Approve or reject. A 200 means the decision was recorded; read `operation.status` for
    what happened to the action itself."""
    return approvals.decide(db, user, approval_id, body.decision, body.note, adapter, settings)
