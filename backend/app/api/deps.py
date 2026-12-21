from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AuthenticationError, PermissionDenied
from app.core.permissions import Permission
from app.integrations.base import OperationsAdapter
from app.models import User
from app.security.gate import SecurityGate
from app.services import audit
from app.services.auth import authenticate

_bearer = HTTPBearer(auto_error=False)


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as db:
        yield db


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_adapter(request: Request) -> OperationsAdapter:
    return request.app.state.adapter


def get_gate(request: Request) -> SecurityGate:
    return request.app.state.gate


DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
Adapter = Annotated[OperationsAdapter, Depends(get_adapter)]
Gate = Annotated[SecurityGate, Depends(get_gate)]


SESSION_COOKIE = "supportiq_session"
_CSRF_HEADER = "X-SupportIQ-Request"


def get_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    """The token from the Authorization header, or from the browser's session cookie."""
    if credentials is not None:
        return credentials.credentials
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise AuthenticationError("Sign in to continue")
    # Browsers attach cookies to requests made by other sites. Those sites cannot add this
    # header, so requiring it blocks forged changes. SameSite=Strict is the first defence.
    if request.method not in ("GET", "HEAD", "OPTIONS") and _CSRF_HEADER not in request.headers:
        raise PermissionDenied(f"The {_CSRF_HEADER} header is required")
    return token


def get_current_user(
    db: DbSession,
    settings: AppSettings,
    token: Annotated[str, Depends(get_token)],
) -> User:
    return authenticate(db, token, settings)


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_any(*permissions: Permission) -> Callable[..., User]:
    """Require at least one permission, and audit refusals."""

    def dependency(request: Request, db: DbSession, user: CurrentUser) -> User:
        if user.permissions.isdisjoint(permissions):
            audit.record_denied(
                db,
                "access",
                actor_id=user.id,
                reason="missing_permission",
                method=request.method,
                path=request.url.path,
            )
            raise PermissionDenied("You do not have permission to do this")
        return user

    return dependency
