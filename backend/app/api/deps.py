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


def get_current_user(
    db: DbSession,
    settings: AppSettings,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise AuthenticationError("Sign in to continue")
    return authenticate(db, credentials.credentials, settings)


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
