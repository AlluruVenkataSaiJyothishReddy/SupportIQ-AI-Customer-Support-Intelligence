import uuid

from pydantic import BaseModel, Field

from app.schemas.text import StorableText


class LoginRequest(BaseModel):
    email: StorableText = Field(max_length=320)
    password: StorableText = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - the scheme name, not a secret
    expires_in: int


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    roles: list[str]
    permissions: list[str]
    is_demo: bool
