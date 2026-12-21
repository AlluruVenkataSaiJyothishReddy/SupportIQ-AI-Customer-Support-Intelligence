from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import RoleName
from app.core.security import hash_password
from app.models import Role, User
from app.services import audit

MIN_PASSWORD_LENGTH = 12


def create_user(
    db: Session, *, email: str, full_name: str, password: str, role: RoleName, is_demo: bool = False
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
        db, "user.create", "success", target_type="user", target_id=user.id, role=role.value
    )
    db.commit()
    return user
