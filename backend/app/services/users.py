import uuid

from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, PermissionDenied
from app.core.permissions import RoleName
from app.core.security import hash_password
from app.models import Role, User
from app.schemas.users import UserCreate, UserUpdate
from app.services import audit

MIN_PASSWORD_LENGTH = 12


def create_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    role: RoleName,
    is_demo: bool = False,
    actor_id: uuid.UUID | None = None,
) -> User:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    email = TypeAdapter(EmailStr).validate_python(email).lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise ValueError(f"{email} already exists")
    role_row = db.get(Role, role.value)
    if role_row is None:
        raise RuntimeError("Roles are missing; run the database migrations first")
    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        roles=[role_row],
        is_demo=is_demo,
    )
    db.add(user)
    db.flush()
    audit.record(
        db,
        "user.create",
        "success",
        actor_id=actor_id,
        target_type="user",
        target_id=user.id,
        role=role.value,
    )
    db.commit()
    return user


def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.is_active.desc(), User.full_name)))


def add_user(db: Session, admin: User, data: UserCreate) -> User:
    try:
        return create_user(
            db,
            email=data.email,
            full_name=data.full_name,
            password=data.password,
            role=data.role,
            actor_id=admin.id,
        )
    except ValueError as exc:
        raise Conflict(str(exc)) from exc


def update_user(db: Session, admin: User, user_id: uuid.UUID, changes: UserUpdate) -> User:
    # So nobody can lock everyone out, or give themselves the power to approve refunds.
    if user_id == admin.id:
        raise PermissionDenied("You cannot change your own role or deactivate yourself")
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise NotFound("User not found")
    detail = changes.model_dump(mode="json", exclude_none=True)
    if changes.role is not None:
        detail["previous_roles"] = sorted(r.name for r in user.roles)
        user.roles = [db.get(Role, changes.role.value)]
    if changes.is_active is not None:
        user.is_active = changes.is_active
        if not changes.is_active:
            user.token_version = User.token_version + 1  # old sessions stay dead if reactivated
    audit.record(
        db,
        "user.update",
        "success",
        actor_id=admin.id,
        target_type="user",
        target_id=user_id,
        **detail,
    )
    db.commit()
    return user
