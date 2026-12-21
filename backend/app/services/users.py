import uuid

from pydantic import EmailStr, TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, PermissionDenied, ServiceUnavailable
from app.core.permissions import RoleName
from app.core.security import hash_password
from app.models import Role, User
from app.schemas.users import SignUp, UserCreate, UserUpdate
from app.services import audit

MIN_PASSWORD_LENGTH = 12
# So that a script cannot fill the database, or hide real requests among thousands.
MAX_WAITING = 200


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


def sign_up(db: Session, data: SignUp) -> None:
    """Ask for an account. It cannot be used until an admin approves it and chooses the role.

    An address that is already taken gets the same answer, so this does not reveal who has one.
    """
    password_hash = hash_password(data.password)  # always, so both cases take as long
    email = data.email.lower()
    waiting = db.scalar(select(func.count()).where(User.awaiting_approval))
    if waiting >= MAX_WAITING:
        raise ServiceUnavailable("New accounts cannot be requested right now. Try again later.")
    user = User(
        email=email,
        full_name=data.full_name,
        password_hash=password_hash,
        roles=[db.get(Role, RoleName.AGENT.value)],
        is_active=False,
        awaiting_approval=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        audit.record(db, "user.sign_up", "denied", reason="email_taken")
    else:
        audit.record(db, "user.sign_up", "success", target_type="user", target_id=user.id)
    db.commit()


def decline(db: Session, admin: User, user_id: uuid.UUID) -> None:
    """Delete a request for an account. An account that was ever active cannot be deleted."""
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise NotFound("User not found")
    if not user.awaiting_approval:
        raise Conflict("Only a request that is still waiting can be declined")
    db.delete(user)
    audit.record(
        db,
        "user.decline",
        "success",
        actor_id=admin.id,
        target_type="user",
        target_id=user_id,
    )
    db.commit()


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
        if changes.is_active and user.awaiting_approval:
            user.awaiting_approval = False
            detail["approved_sign_up"] = True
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
