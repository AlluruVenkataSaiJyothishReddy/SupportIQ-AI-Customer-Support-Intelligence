"""Application settings. Secrets have no defaults, so a misconfigured app fails to start."""

from decimal import Decimal
from enum import StrEnum
from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class OperationsMode(StrEnum):
    DEMO = "demo"
    SANDBOX = "sandbox"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: SecretStr
    jwt_secret: SecretStr = Field(min_length=32)
    approval_signing_key: SecretStr = Field(min_length=32)

    access_token_minutes: int = Field(default=30, ge=1, le=720)
    max_failed_logins: int = Field(default=5, ge=1)
    lockout_minutes: int = Field(default=15, ge=1)

    approval_ttl_minutes: int = Field(default=60, ge=1, le=10_080)
    reviewer_refund_limit: Decimal = Field(default=Decimal("100.00"), ge=0)
    max_refund_amount: Decimal = Field(default=Decimal("5000.00"), gt=0)

    operations_mode: OperationsMode = OperationsMode.DEMO

    @model_validator(mode="after")
    def _keys_must_differ(self) -> "Settings":
        if self.jwt_secret.get_secret_value() == self.approval_signing_key.get_secret_value():
            raise ValueError("JWT_SECRET and APPROVAL_SIGNING_KEY must be different values")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
