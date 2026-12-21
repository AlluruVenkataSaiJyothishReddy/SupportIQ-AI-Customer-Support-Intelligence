import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.permissions import RoleName
from app.schemas.text import StorableText
from app.schemas.tickets import ShortText

MIN_PASSWORD_LENGTH = 6  # also in frontend/src/password.ts
NewPassword = Annotated[StorableText, Field(min_length=MIN_PASSWORD_LENGTH, max_length=256)]


class ManagedUser(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    roles: list[str]
    is_active: bool
    awaiting_approval: bool
    is_demo: bool
    created_at: datetime


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserCreate(_Input):
    email: EmailStr
    full_name: ShortText
    password: NewPassword
    role: RoleName


class SignUp(_Input):
    """No role: extra fields are refused, so nobody can ask for more access than an agent."""

    email: EmailStr
    full_name: ShortText
    password: NewPassword


class UserUpdate(_Input):
    role: RoleName | None = None
    is_active: bool | None = None


class PasswordChange(_Input):
    current_password: StorableText = Field(min_length=1, max_length=256)
    new_password: NewPassword


class SystemStatus(BaseModel):
    """What is switched on. Never includes keys or addresses with credentials."""

    operations_mode: str
    ai_configured: bool
    chat_model: str
    security_model: str
    ai_requests_per_minute: int
    security_timeout_seconds: float
    reviewer_refund_limit: str
    max_refund_amount: str
    approval_ttl_minutes: int
    session_minutes: int
    session_max_hours: int
    max_failed_logins: int
    lockout_minutes: int
