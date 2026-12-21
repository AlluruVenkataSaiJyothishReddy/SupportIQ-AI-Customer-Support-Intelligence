"""Application settings. Secrets have no defaults, so a misconfigured app fails to start."""

from decimal import Decimal
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, HttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class OperationsMode(StrEnum):
    DEMO = "demo"
    SANDBOX = "sandbox"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True, populate_by_name=True
    )

    database_url: SecretStr
    jwt_secret: SecretStr = Field(min_length=32)
    approval_signing_key: SecretStr = Field(min_length=32)

    access_token_minutes: int = Field(default=30, ge=1, le=720)
    # A browser session is renewed while in use, but never lasts longer than this.
    session_max_hours: int = Field(default=12, ge=1, le=72)
    # Turn off only for local development over plain http.
    cookie_secure: bool = True
    # People may ask for an account. An admin still has to approve each one.
    sign_up_enabled: bool = True
    max_failed_logins: int = Field(default=5, ge=1)
    lockout_minutes: int = Field(default=15, ge=1)

    approval_ttl_minutes: int = Field(default=60, ge=1, le=10_080)
    reviewer_refund_limit: Decimal = Field(default=Decimal("100.00"), ge=0)
    max_refund_amount: Decimal = Field(default=Decimal("5000.00"), gt=0)

    operations_mode: OperationsMode = OperationsMode.DEMO

    # Used only when OPERATIONS_MODE=sandbox.
    sandbox_base_url: HttpUrl | None = None
    sandbox_api_key: SecretStr | None = None
    operations_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    # After this long an unanswered operation can no longer be in flight, so it may be settled.
    operation_stale_minutes: int = Field(default=5, ge=2)

    # Optional. Without a key every sensitive AI action is refused; the rest of the app works.
    llm_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("LLM_API_KEY", "GROQ_API_KEY")
    )
    llm_base_url: HttpUrl = HttpUrl("https://api.groq.com/openai/v1/")
    security_model: str = "openai/gpt-oss-safeguard-20b"
    security_timeout_seconds: float = Field(default=8.0, gt=0, le=60)
    chat_model: str = "openai/gpt-oss-120b"
    chat_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    # Per person, because each request uses the AI provider's quota.
    ai_requests_per_minute: int = Field(default=20, ge=1)
    # Search vectors. They can be rebuilt from the database.
    chroma_dir: Path = Path(".data/chroma")

    @field_validator("llm_api_key", "sandbox_api_key")
    @classmethod
    def _blank_key_is_no_key(cls, value: SecretStr | None) -> SecretStr | None:
        return value if value and value.get_secret_value().strip() else None

    @field_validator("llm_base_url", "sandbox_base_url")
    @classmethod
    def _key_needs_https(cls, value: HttpUrl | None) -> HttpUrl | None:
        if value is None:
            return None
        if value.scheme != "https" and value.host not in ("localhost", "127.0.0.1"):
            raise ValueError("must use https, or the API key would be sent in the clear")
        return value

    @model_validator(mode="after")
    def _keys_must_differ(self) -> "Settings":
        if self.jwt_secret.get_secret_value() == self.approval_signing_key.get_secret_value():
            raise ValueError("JWT_SECRET and APPROVAL_SIGNING_KEY must be different values")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
