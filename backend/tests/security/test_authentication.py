from datetime import timedelta

import jwt
import pytest

from app.core.security import create_access_token, utcnow
from tests.conftest import PASSWORD


def login(world, email="agent@example.com", password=PASSWORD):
    return world.client.post("/api/v1/auth/login", json={"email": email, "password": password})


def me(world, token):
    return world.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})


def test_login_returns_identity_and_permissions(world):
    r = login(world, email=" Agent@Example.com ")
    assert r.status_code == 200
    body = me(world, r.json()["access_token"]).json()
    assert body["roles"] == ["agent"]
    assert "approvals.decide.refund" not in body["permissions"]


def test_wrong_password_and_unknown_account_look_identical(world):
    wrong, unknown = login(world, password="nope"), login(world, email="ghost@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert [a.detail["reason"] for a in world.audit("auth.login")] == [
        "bad_password",
        "unknown_account",
    ]


def test_account_locks_after_repeated_failures_then_recovers(world):
    for _ in range(world.settings.max_failed_logins):
        assert login(world, password="nope").status_code == 401
    assert login(world).status_code == 401  # right password, still locked
    world.sql("UPDATE users SET locked_until = now() - interval '1 second'")
    assert login(world).status_code == 200


def _claims(world, **changes):
    now = utcnow()
    claims = {
        "sub": str(world.users["manager"].id),
        "ver": 0,
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "iss": "supportiq",
        "aud": "supportiq-api",
    } | changes
    return {k: v for k, v in claims.items() if v is not None}


def test_forged_token_baseline_is_valid(world):
    """Guards the parametrised test below: unmodified claims must be accepted."""
    good = jwt.encode(_claims(world), world.settings.jwt_secret.get_secret_value(), "HS256")
    assert me(world, good).status_code == 200


@pytest.mark.parametrize(
    "changes",
    [
        {"exp": utcnow() - timedelta(minutes=1)},
        {"exp": None},
        {"ver": None},
        {"aud": "another-api"},
        {"iss": "someone-else"},
        {"sub": "not-a-uuid"},
        {"sub": "00000000-0000-0000-0000-000000000000"},
        {"ver": 99},
    ],
)
def test_bad_claims_are_rejected(world, changes):
    token = jwt.encode(
        _claims(world, **changes), world.settings.jwt_secret.get_secret_value(), "HS256"
    )
    assert me(world, token).status_code == 401


def test_wrong_key_unsigned_and_garbage_tokens_are_rejected(world):
    assert me(world, jwt.encode(_claims(world), "x" * 40, "HS256")).status_code == 401
    assert me(world, jwt.encode(_claims(world), None, "none")).status_code == 401
    assert me(world, "garbage").status_code == 401
    assert world.client.get("/api/v1/auth/me").status_code == 401


def test_logout_invalidates_existing_tokens(world):
    headers = world.auth("agent")
    assert world.client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert world.client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_deactivated_user_loses_access_immediately(world):
    headers = world.auth("manager")
    world.sql("UPDATE users SET is_active = false WHERE email = 'manager@example.com'")
    assert world.client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert login(world, email="manager@example.com").status_code == 401


def test_unstorable_text_is_a_validation_error(world):
    assert login(world, email="a\x00@example.com").status_code == 422


def test_token_holds_no_roles(world):
    token = create_access_token(world.users["manager"].id, 0, world.settings)
    claims = jwt.decode(token, options={"verify_signature": False})
    assert set(claims) == {"sub", "ver", "iat", "exp", "iss", "aud"}
