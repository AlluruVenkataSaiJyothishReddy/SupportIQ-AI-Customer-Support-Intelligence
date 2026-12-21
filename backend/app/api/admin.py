import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Adapter, AppSettings, DbSession, Gate, require_any
from app.core.permissions import Permission
from app.models import User
from app.schemas.users import ManagedUser, SystemStatus, UserCreate, UserUpdate
from app.services import users

router = APIRouter(prefix="/api/v1", tags=["admin"])
Admin = Annotated[User, Depends(require_any(Permission.USERS_MANAGE))]


def _describe(user: User) -> ManagedUser:
    return ManagedUser(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        roles=sorted(r.name for r in user.roles),
        is_active=user.is_active,
        awaiting_approval=user.awaiting_approval,
        is_demo=user.is_demo,
        created_at=user.created_at,
    )


@router.get("/users")
def list_users(db: DbSession, _: Admin) -> list[ManagedUser]:
    return [_describe(u) for u in users.list_users(db)]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, db: DbSession, admin: Admin) -> ManagedUser:
    return _describe(users.add_user(db, admin, body))


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: UserUpdate, db: DbSession, admin: Admin) -> ManagedUser:
    return _describe(users.update_user(db, admin, user_id, body))


@router.delete("/users/{user_id}", status_code=204)
def decline_sign_up(user_id: uuid.UUID, db: DbSession, admin: Admin) -> None:
    """Only for a request that is still waiting. Real accounts are deactivated instead."""
    users.decline(db, admin, user_id)


@router.get("/system/status", dependencies=[Depends(require_any(Permission.AUDIT_READ))])
def system_status(settings: AppSettings, adapter: Adapter, gate: Gate) -> SystemStatus:
    return SystemStatus(
        operations_mode=adapter.mode.value,
        ai_configured=gate.classifier_configured,
        chat_model=settings.chat_model,
        security_model=settings.security_model,
        ai_requests_per_minute=settings.ai_requests_per_minute,
        security_timeout_seconds=settings.security_timeout_seconds,
        reviewer_refund_limit=str(settings.reviewer_refund_limit),
        max_refund_amount=str(settings.max_refund_amount),
        approval_ttl_minutes=settings.approval_ttl_minutes,
        session_minutes=settings.access_token_minutes,
        session_max_hours=settings.session_max_hours,
        max_failed_logins=settings.max_failed_logins,
        lockout_minutes=settings.lockout_minutes,
    )
