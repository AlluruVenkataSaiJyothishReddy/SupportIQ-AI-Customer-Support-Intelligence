"""Password hashing, access tokens and approval signatures."""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings
from app.core.errors import AuthenticationError

ALGORITHM = "HS256"
ISSUER = "supportiq"
AUDIENCE = "supportiq-api"

_hasher = PasswordHasher()
# Verified when the account doesn't exist, so response time doesn't reveal which emails are real.
_DUMMY_HASH = _hasher.hash("no-such-account")


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        matches = _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return matches and password_hash is not None


def create_access_token(
    user_id: uuid.UUID,
    token_version: int,
    settings: Settings,
    signed_in_at: datetime | None = None,
) -> str:
    """`signed_in_at` carries the original sign-in time over when a session is renewed."""
    now = utcnow()
    claims = {
        "sub": str(user_id),
        "ver": token_version,
        "iat": now,
        "auth_time": int((signed_in_at or now).timestamp()),
        "exp": now + timedelta(minutes=settings.access_token_minutes),
        "iss": ISSUER,
        "aud": AUDIENCE,
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> tuple[uuid.UUID, int, datetime]:
    """Return (user id, token version, sign-in time). Roles are never read from the token."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["sub", "ver", "exp", "iat", "iss", "aud", "auth_time"]},
        )
        signed_in_at = datetime.fromtimestamp(claims["auth_time"], UTC)
        return uuid.UUID(claims["sub"]), int(claims["ver"]), signed_in_at
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError) as exc:
        raise AuthenticationError("Invalid or expired token") from exc


def sign_payload(payload: dict[str, Any], settings: Settings) -> str:
    """Keyed signature over a canonical JSON form.

    Keyed rather than a plain hash: someone able to edit a database row could recompute a hash,
    but not a signature.
    """
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    key = settings.approval_signing_key.get_secret_value().encode()
    return hmac.new(key, canonical, hashlib.sha256).hexdigest()


def signatures_match(expected: str, actual: str) -> bool:
    return hmac.compare_digest(expected, actual)
