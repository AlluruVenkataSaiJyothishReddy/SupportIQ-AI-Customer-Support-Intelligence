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
        "auth_time": int(now.timestamp()),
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
        {"auth_time": None},
        {"auth_time": 10**20},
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
    assert set(claims) == {"sub", "ver", "iat", "auth_time", "exp", "iss", "aud"}


# --- Browser sessions ---------------------------------------------------------------------

SESSION = "/api/v1/auth/session"
CSRF = {"X-SupportIQ-Request": "1"}


@pytest.fixture
def browser(world):
    """A client that signed in with a cookie. TestClient is https here, as Secure requires."""
    world.client.base_url = "https://testserver"
    r = world.client.post(SESSION, json={"email": "manager@example.com", "password": PASSWORD})
    assert r.status_code == 200
    world.login_response = r
    return world


def test_session_cookie_is_protected_and_the_token_is_not_in_the_body(browser):
    cookie = browser.login_response.headers["set-cookie"]
    for flag in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api"):
        assert flag in cookie
    token = cookie.split("=", 1)[1].split(";")[0]
    assert token not in browser.login_response.text
    assert browser.client.get("/api/v1/auth/me").json()["roles"] == ["manager"]


def test_changes_by_cookie_need_the_custom_header(browser):
    """Another website can make a browser send the cookie, but cannot add the header."""
    approval_id = browser.pending()
    url = f"/api/v1/approvals/{approval_id}/decision"
    assert browser.client.post(url, json={"decision": "approve"}).status_code == 403
    assert browser.adapter.calls == []
    assert browser.client.post(url, json={"decision": "approve"}, headers=CSRF).status_code == 200


def test_signing_out_ends_the_session(browser):
    cookies = dict(browser.client.cookies)
    assert browser.client.delete(SESSION, headers=CSRF).status_code == 204
    assert browser.client.get("/api/v1/auth/me").status_code == 401
    browser.client.cookies.update(cookies)  # a copied cookie is useless too
    assert browser.client.get("/api/v1/auth/me").status_code == 401


def test_sessions_renew_but_not_forever(browser, monkeypatch):
    from app.core import security
    from app.services import auth

    assert browser.client.post(f"{SESSION}/renew", headers=CSRF).status_code == 204
    old = utcnow() - timedelta(hours=browser.settings.session_max_hours, minutes=1)
    token = create_access_token(browser.users["manager"].id, 0, browser.settings, old)
    headers = {"Authorization": f"Bearer {token}"}
    assert browser.client.get("/api/v1/auth/me", headers=headers).status_code == 200
    r = browser.client.post(f"{SESSION}/renew", headers=headers)
    assert r.status_code == 401 and "Sign in again" in r.json()["error"]["message"]

    recent = utcnow() - timedelta(hours=1)
    renewed = auth.renew(
        browser.sessions(),
        create_access_token(browser.users["manager"].id, 0, browser.settings, recent),
        browser.settings,
    )
    _, _, signed_in_at = security.decode_access_token(renewed, browser.settings)
    assert abs(signed_in_at - recent) < timedelta(seconds=2)  # renewal does not reset the clock
