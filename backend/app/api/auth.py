from fastapi import APIRouter

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.schemas.auth import LoginRequest, TokenResponse, UserOut
from app.services import auth

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest, db: DbSession, settings: AppSettings) -> TokenResponse:
    return TokenResponse(
        access_token=auth.login(db, body.email, body.password, settings),
        expires_in=settings.access_token_minutes * 60,
    )


@router.post("/logout", status_code=204)
def logout(db: DbSession, user: CurrentUser) -> None:
    auth.logout(db, user)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        roles=sorted(r.name for r in user.roles),
        permissions=sorted(user.permissions),
        is_demo=user.is_demo,
    )
