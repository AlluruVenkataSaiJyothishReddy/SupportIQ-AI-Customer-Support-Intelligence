"""People can ask for an account, but only an admin can let them in."""

import pytest

from app.main import SIGN_UPS_PER_MINUTE
from app.services import users

URL = "/api/v1/auth/sign-up"
USERS = "/api/v1/users"
NEW = {
    "email": "New.Person@example.com",
    "full_name": "New Person",
    "password": "a long enough password",
}


def sign_up(world, **changes):
    return world.client.post(URL, json=NEW | changes)


def login(world, path="login", password=NEW["password"]):
    body = {"email": NEW["email"], "password": password}
    return world.client.post(f"/api/v1/auth/{path}", json=body)


def find(world):
    r = world.client.get(USERS, headers=world.auth("admin"))
    return next((u for u in r.json() if u["email"] == "new.person@example.com"), None)


@pytest.mark.parametrize("path", ["login", "session"])
def test_a_new_account_cannot_be_used_before_approval(world, path):
    r = sign_up(world)
    assert (r.status_code, r.json()) == (202, None)
    assert "set-cookie" not in r.headers
    r = login(world, path)
    assert r.status_code == 403 and "waiting for an administrator" in r.text
    assert "set-cookie" not in r.headers and "access_token" not in r.text
    waiting = find(world)
    assert (waiting["is_active"], waiting["awaiting_approval"]) == (False, True)


def test_an_admin_approves_and_chooses_the_role(world):
    sign_up(world)
    url = f"{USERS}/{find(world)['id']}"
    change = {"role": "reviewer", "is_active": True}
    for who in ("manager", "reviewer", "agent"):
        assert world.client.patch(url, headers=world.auth(who), json=change).status_code == 403
        assert world.client.delete(url, headers=world.auth(who)).status_code == 403
    assert login(world).status_code == 403
    r = world.client.patch(url, headers=world.auth("admin"), json=change)
    assert (r.json()["roles"], r.json()["awaiting_approval"]) == (["reviewer"], False)
    assert login(world).status_code == 200
    assert world.audit("user.update")[0].detail["approved_sign_up"] is True
    # From here on it is a real account, with history to keep.
    assert world.client.delete(url, headers=world.auth("admin")).status_code == 409


def test_choosing_a_role_alone_does_not_let_anyone_in(world):
    sign_up(world)
    url = f"{USERS}/{find(world)['id']}"
    world.client.patch(url, headers=world.auth("admin"), json={"role": "manager"})
    assert login(world).status_code == 403


def test_a_declined_request_is_deleted_even_after_sign_in_attempts(world):
    sign_up(world)
    login(world)
    login(world, password="wrong")
    url = f"{USERS}/{find(world)['id']}"
    assert world.client.delete(url, headers=world.auth("admin")).status_code == 204
    assert find(world) is None
    assert login(world).status_code == 401
    assert world.client.delete(url, headers=world.auth("admin")).status_code == 404
    assert len(world.audit("user.decline")) == 1


@pytest.mark.parametrize(
    "extra",
    [{"role": "admin"}, {"roles": ["admin"]}, {"is_active": True}, {"password": "short"}],
)
def test_nobody_can_ask_for_a_role_or_skip_approval(world, extra):
    assert sign_up(world, **extra).status_code == 422
    assert find(world) is None


@pytest.mark.parametrize(("password", "status"), [("abcde", 422), ("abcdef", 202)])
def test_a_password_needs_six_characters(world, password, status):
    assert sign_up(world, password=password).status_code == status


def test_a_taken_address_gets_the_same_answer_and_changes_nothing(world):
    fresh, taken = sign_up(world), sign_up(world, email="AGENT@example.com")
    assert (fresh.status_code, fresh.content) == (taken.status_code, taken.content)
    assert world.client.get("/api/v1/auth/me", headers=world.auth("agent")).status_code == 200
    [(name,)] = world.sql("SELECT full_name FROM users WHERE email = 'agent@example.com'")
    assert name == "agent"


def test_a_wrong_password_does_not_reveal_a_waiting_request(world):
    sign_up(world)
    r = login(world, password="wrong")
    assert r.status_code == 401 and "waiting" not in r.text


def test_sign_ups_are_limited(world, monkeypatch):
    monkeypatch.setattr(users, "MAX_WAITING", 1)
    assert sign_up(world).status_code == 202
    assert sign_up(world, email="two@example.com").status_code == 503
    for _ in range(SIGN_UPS_PER_MINUTE - 2):
        sign_up(world)
    r = sign_up(world)
    assert r.status_code == 429 and "sign-ups" in r.text


def test_sign_up_can_be_turned_off(world):
    world.settings.sign_up_enabled = False
    assert sign_up(world).status_code == 403
    assert find(world) is None
