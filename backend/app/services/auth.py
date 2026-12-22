from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AuthenticationError, PermissionDenied
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    utcnow,
    verify_password,
)
from app.models import User
from app.services import audit

_LOGIN_FAILED = "Incorrect email or password"


def _count_failure(user: User, settings: Settings) -> None:
    user.failed_logins += 1
    if user.failed_logins >= settings.max_failed_logins:
        user.locked_until = utcnow() + timedelta(minutes=settings.lockout_minutes)
        user.failed_logins = 0


def login(db: Session, email: str, password: str, settings: Settings) -> str:
    """Return an access token. Every failure gives the same message, to avoid leaking accounts."""
    # The row lock makes concurrent guesses count one by one.
    user = db.scalar(select(User).where(User.email == email.strip().lower()).with_for_update())
    password_ok = verify_password(password, user.password_hash if user else None)
    now = utcnow()

    if user is None:
        reason = "unknown_account"
    elif not user.is_active and not user.awaiting_approval:
        reason = "inactive"
    elif user.locked_until and user.locked_until > now:
        reason = "locked"
    elif not password_ok:
        reason = "bad_password"
        _count_failure(user, settings)
    elif user.awaiting_approval:
        # Only someone who knows the password is told. The request may be deleted later, so it is
        # not recorded as the actor: audit entries must keep pointing at an existing user.
        audit.record(
            db,
            "auth.login",
            "denied",
            target_type="user",
            target_id=user.id,
            reason="awaiting_approval",
        )
        db.commit()
        raise PermissionDenied("Your account is waiting for an administrator to approve it")
    else:
        user.failed_logins = 0
        user.locked_until = None
        audit.record(db, "auth.login", "success", actor_id=user.id)
        db.commit()
        return create_access_token(user.id, user.token_version, settings)

    known = user is not None and not user.awaiting_approval
    audit.record(db, "auth.login", "denied", actor_id=user.id if known else None, reason=reason)
    db.commit()
    raise AuthenticationError(_LOGIN_FAILED)


def authenticate(db: Session, token: str, settings: Settings) -> User:
    """Load the user behind a token. Roles and status come from the database on every request."""
    user_id, version, _ = decode_access_token(token, settings)
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.token_version != version:
        raise AuthenticationError("Invalid or expired token")
    return user


def renew(db: Session, token: str, settings: Settings) -> str:
    """Swap a valid token for a fresh one, up to the maximum session length."""
    user = authenticate(db, token, settings)
    _, _, signed_in_at = decode_access_token(token, settings)
    if utcnow() - signed_in_at > timedelta(hours=settings.session_max_hours):
        raise AuthenticationError("Your session has ended. Sign in again.")
    return create_access_token(user.id, user.token_version, settings, signed_in_at)


def logout(db: Session, user: User) -> None:
    """Invalidate every token issued to this user, on all devices."""
    user.token_version = User.token_version + 1
    audit.record(db, "auth.logout", "success", actor_id=user.id)
    db.commit()


def change_password(db: Session, user: User, current: str, new: str, settings: Settings) -> str:
    """Set a new password, end every other session, and return a token for this one."""
    user = db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # Demo accounts are shared, so one visitor must not lock the next one out.
    if user.is_demo:
        audit.record(db, "auth.password_change", "denied", actor_id=user.id, reason="demo_account")
        db.commit()
        raise PermissionDenied("Shared demo accounts cannot change their password")
    # Guesses count towards the sign-in lock, so an open session cannot be used to try passwords.
    locked = user.locked_until is not None and user.locked_until > utcnow()
    if locked or not verify_password(current, user.password_hash):
        if not locked:
            _count_failure(user, settings)
        reason = "locked" if locked else "bad_password"
        audit.record(db, "auth.password_change", "denied", actor_id=user.id, reason=reason)
        db.commit()
        raise PermissionDenied(
            "Too many attempts. Try again later." if locked else "Current password is incorrect"
        )
    user.password_hash = hash_password(new)
    user.token_version += 1
    user.failed_logins = 0
    audit.record(db, "auth.password_change", "success", actor_id=user.id)
    db.commit()
    return create_access_token(user.id, user.token_version, settings)
