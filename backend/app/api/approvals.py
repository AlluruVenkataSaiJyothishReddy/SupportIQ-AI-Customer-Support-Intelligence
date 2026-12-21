import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Adapter, AppSettings, DbSession, require_any
from app.core.config import Settings
from app.core.permissions import Permission
from app.core.security import utcnow
from app.integrations.base import OperationsAdapter
from app.models import ApprovalRequest, ApprovalStatus, User
from app.schemas.approvals import ApprovalCreate, ApprovalDecision, ApprovalFigures, ApprovalOut
from app.services import approvals
from app.services.analytics import DataSet, Range, default_dataset, window_for

router = APIRouter(prefix="/api/v1/approvals", tags=["approvals"])

Requester = Annotated[User, Depends(require_any(Permission.APPROVALS_REQUEST))]
Reader = Annotated[
    User, Depends(require_any(Permission.APPROVALS_READ_OWN, Permission.APPROVALS_READ_ALL))
]
# A first gate only; the service then checks the permission for the specific action.
Reviewer = Annotated[
    User, Depends(require_any(Permission.DECIDE_REFUND, Permission.DECIDE_CANCEL_ORDER))
]


def _describe(
    approval: ApprovalRequest, user: User, adapter: OperationsAdapter, settings: Settings
) -> ApprovalOut:
    out = ApprovalOut.model_validate(approval)
    out.cannot_decide = approvals.why_not_decide(user, approval, adapter, settings)
    return out


@router.post("", status_code=201)
def create(
    body: ApprovalCreate, db: DbSession, user: Requester, adapter: Adapter, settings: AppSettings
) -> ApprovalOut:
    made = approvals.create_request(db, user, body.ticket_id, body.request, adapter, settings)
    return _describe(made, user, adapter, settings)


@router.get("")
def list_all(
    db: DbSession,
    user: Reader,
    adapter: Adapter,
    settings: AppSettings,
    ticket_id: uuid.UUID | None = None,
    dataset: DataSet | None = None,
    status: ApprovalStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ApprovalOut]:
    is_demo = None if dataset is None else dataset is DataSet.DEMO
    found = approvals.list_requests(db, user, status, limit, offset, ticket_id, is_demo)
    return [_describe(a, user, adapter, settings) for a in found]


@router.get("/figures")
def figures(
    db: DbSession,
    user: Reader,
    adapter: Adapter,
    settings: AppSettings,
    dataset: DataSet | None = None,
    range: Range = Range.MONTHS_6,  # noqa: A002 - the public query parameter name
) -> ApprovalFigures:
    dataset = dataset or default_dataset(db)
    start = window_for(range, utcnow()).start
    return approvals.figures(db, user, dataset is DataSet.DEMO, start, adapter, settings)


@router.get("/{approval_id}")
def get(
    approval_id: uuid.UUID, db: DbSession, user: Reader, adapter: Adapter, settings: AppSettings
) -> ApprovalOut:
    return _describe(approvals.get_request(db, user, approval_id), user, adapter, settings)


@router.post("/{approval_id}/decision")
def decide(
    approval_id: uuid.UUID,
    body: ApprovalDecision,
    db: DbSession,
    user: Reviewer,
    adapter: Adapter,
    settings: AppSettings,
) -> ApprovalOut:
    """Approve or reject. A 200 means the decision was recorded; read `operation.status` for
    what happened to the action itself."""
    decided = approvals.decide(db, user, approval_id, body.decision, body.note, adapter, settings)
    return _describe(decided, user, adapter, settings)
