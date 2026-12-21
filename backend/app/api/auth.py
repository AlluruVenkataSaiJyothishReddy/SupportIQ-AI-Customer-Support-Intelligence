from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import SESSION_COOKIE, AppSettings, CurrentUser, DbSession, get_token
from app.core.config import Settings
from app.core.errors import PermissionDenied
from app.models import User
from app.schemas.auth import LoginRequest, TokenResponse, UserOut
from app.schemas.users import PasswordChange, SignUp
from app.services import auth, users

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest, db: DbSession, settings: AppSettings) -> TokenResponse:
    return TokenResponse(
        access_token=auth.login(db, body.email, body.password, settings),
        expires_in=settings.access_token_minutes * 60,
    )


@router.post("/sign-up", status_code=202)
def sign_up(body: SignUp, request: Request, db: DbSession, settings: AppSettings) -> None:
    """Ask for an account. The answer is the same whether or not the address is already used."""
    if not settings.sign_up_enabled:
        raise PermissionDenied("Sign-up is turned off. Ask an administrator for an account.")
    request.app.state.sign_up_limiter.hit(request.client.host if request.client else "")
    users.sign_up(db, body)


@router.post("/logout", status_code=204)
def logout(db: DbSession, user: CurrentUser) -> None:
    auth.logout(db, user)


def _describe(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        roles=sorted(r.name for r in user.roles),
        permissions=sorted(user.permissions),
        is_demo=user.is_demo,
    )


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return _describe(user)


# Browser sessions. The token goes into a cookie that page scripts cannot read, so a script
# injection cannot steal it, and it never appears in the response body.


def _set_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.access_token_minutes * 60,
        path="/api",
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
    )


@router.post("/session")
def start_session(
    body: LoginRequest, response: Response, db: DbSession, settings: AppSettings
) -> UserOut:
    token = auth.login(db, body.email, body.password, settings)
    _set_cookie(response, token, settings)
    return _describe(auth.authenticate(db, token, settings))


@router.post("/session/renew", status_code=204)
def renew_session(
    response: Response,
    db: DbSession,
    settings: AppSettings,
    token: Annotated[str, Depends(get_token)],
) -> None:
    _set_cookie(response, auth.renew(db, token, settings), settings)


@router.delete("/session", status_code=204)
def end_session(response: Response, db: DbSession, user: CurrentUser) -> None:
    auth.logout(db, user)
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChange,
    response: Response,
    db: DbSession,
    user: CurrentUser,
    settings: AppSettings,
) -> None:
    """Signs out every other session. This browser stays signed in through a new cookie."""
    token = auth.change_password(db, user, body.current_password, body.new_password, settings)
    _set_cookie(response, token, settings)
