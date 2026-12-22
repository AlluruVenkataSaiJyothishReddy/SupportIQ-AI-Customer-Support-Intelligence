"""Managing accounts, changing passwords, and what the system status reveals."""

import pytest

from tests.conftest import PASSWORD

USERS = "/api/v1/users"
NEW = {
    "email": "New.Person@example.com",
    "full_name": "New Person",
    "password": "a long enough password",
    "role": "agent",
}
CHANGE = {"current_password": PASSWORD, "new_password": "another long password"}


def user_url(world, name):
    return f"{USERS}/{world.users[name].id}"


def login(world, email, password):
    r = world.client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return r.status_code


def me(world, who):
    return world.client.get("/api/v1/auth/me", headers=world.auth(who)).status_code


def test_only_admins_manage_accounts(world):
    for who in ("manager", "reviewer", "agent"):
        headers = world.auth(who)
        assert world.client.get(USERS, headers=headers).status_code == 403
        assert world.client.post(USERS, headers=headers, json=NEW).status_code == 403
        r = world.client.patch(user_url(world, who), headers=headers, json={"role": "admin"})
        assert r.status_code == 403
    assert world.client.get(USERS).status_code == 401


def test_admin_creates_an_account_that_can_sign_in(world):
    r = world.client.post(USERS, headers=world.auth("admin"), json=NEW)
    assert r.status_code == 201, r.text
    assert (r.json()["email"], r.json()["roles"]) == ("new.person@example.com", ["agent"])
    assert "password" not in r.text
    assert login(world, NEW["email"], NEW["password"]) == 200
    assert world.client.post(USERS, headers=world.auth("admin"), json=NEW).status_code == 409
    [entry] = world.audit("user.create")
    assert entry.actor_id == world.users["admin"].id and NEW["password"] not in str(entry.detail)


@pytest.mark.parametrize("change", [{"password": "short"}, {"role": "owner"}, {"email": "x"}])
def test_bad_accounts_are_refused(world, change):
    r = world.client.post(USERS, headers=world.auth("admin"), json=NEW | change)
    assert r.status_code == 422


@pytest.mark.parametrize("change", [{"role": "manager"}, {"is_active": False}])
def test_admins_cannot_change_themselves(world, change):
    r = world.client.patch(user_url(world, "admin"), headers=world.auth("admin"), json=change)
    assert r.status_code == 403
    assert me(world, "admin") == 200


def test_a_role_change_applies_to_the_open_session(world):
    approval = world.pending()
    world.auth("reviewer")
    r = world.client.patch(
        user_url(world, "reviewer"), headers=world.auth("admin"), json={"role": "agent"}
    )
    assert r.json()["roles"] == ["agent"]
    assert world.decide(approval).status_code == 403
    [entry] = world.audit("user.update")
    assert entry.detail == {"role": "agent", "previous_roles": ["reviewer"]}


def test_deactivating_ends_sessions_and_reactivating_does_not_restore_them(world):
    assert me(world, "agent") == 200
    for active in (False, True):
        r = world.client.patch(
            user_url(world, "agent"), headers=world.auth("admin"), json={"is_active": active}
        )
        assert r.json()["is_active"] is active
        assert me(world, "agent") == 401
        assert login(world, "agent@example.com", PASSWORD) == (200 if active else 401)


def test_password_change_ends_other_sessions(world):
    url, old = "/api/v1/auth/password", world.auth("agent")
    assert world.client.post(url, json=CHANGE).status_code == 401
    r = world.client.post(url, headers=old, json=CHANGE | {"new_password": "short"})
    assert r.status_code == 422
    r = world.client.post(url, headers=old, json=CHANGE)
    assert r.status_code == 204
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert me(world, "agent") == 401
    assert login(world, "agent@example.com", PASSWORD) == 401
    assert login(world, "agent@example.com", CHANGE["new_password"]) == 200


def test_shared_demo_accounts_cannot_change_their_password(world):
    world.sql("UPDATE users SET is_demo = true WHERE email = 'agent@example.com'")
    r = world.client.post("/api/v1/auth/password", headers=world.auth("agent"), json=CHANGE)
    assert r.status_code == 403
    assert me(world, "agent") == 200  # still signed in
    assert login(world, "agent@example.com", PASSWORD) == 200
    assert login(world, "agent@example.com", CHANGE["new_password"]) == 401
    assert world.audit("auth.password_change")[-1].detail["reason"] == "demo_account"


def test_an_open_session_cannot_be_used_to_guess_the_password(world):
    url, headers = "/api/v1/auth/password", world.auth("agent")
    for _ in range(world.settings.max_failed_logins):
        r = world.client.post(url, headers=headers, json=CHANGE | {"current_password": "guess"})
        assert r.status_code == 403
    r = world.client.post(url, headers=headers, json=CHANGE)  # right, but now locked
    assert r.status_code == 403
    assert login(world, "agent@example.com", CHANGE["new_password"]) == 401
    reasons = [e.detail["reason"] for e in world.audit("auth.password_change")]
    assert reasons[-1] == "locked"


def test_system_status_shows_no_secrets(world):
    url = "/api/v1/system/status"
    for who in ("agent", "reviewer"):
        assert world.client.get(url, headers=world.auth(who)).status_code == 403
    r = world.client.get(url, headers=world.auth("admin"))
    body = r.json()
    assert (body["operations_mode"], body["reviewer_refund_limit"]) == ("demo", "100.00")
    for secret in ("j" * 40, "a" * 40, "postgresql"):
        assert secret not in r.text


def test_audit_log_names_who_did_it(world):
    world.pending()
    r = world.client.get("/api/v1/audit-logs", headers=world.auth("admin"))
    assert {"agent", "admin"} <= {e["actor_name"] for e in r.json()}
