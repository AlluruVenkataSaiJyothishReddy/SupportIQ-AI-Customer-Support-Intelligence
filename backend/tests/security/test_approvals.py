import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.integrations.base import OperationRejected, OperationResult
from app.models import OperationStatus


def reasons(world, event="approval.decide"):
    return [a.detail.get("reason") for a in world.audit(event) if a.outcome == "denied"]


def assert_untouched(world, approval_id):
    [(status,)] = world.sql("SELECT status FROM approval_requests WHERE id = :i", i=approval_id)
    assert status == "pending"
    assert world.adapter.calls == []
    assert world.sql("SELECT count(*) FROM business_operations") == [(0,)]


# --- Who may decide -----------------------------------------------------------------------


def test_every_approval_route_requires_login(world):
    approval_id = world.pending()
    url = f"/api/v1/approvals/{approval_id}"
    assert world.client.post(f"{url}/decision", json={"decision": "approve"}).status_code == 401
    assert world.client.get(url).status_code == 401
    assert world.client.get("/api/v1/approvals").status_code == 401
    assert world.client.post("/api/v1/approvals", json={}).status_code == 401
    assert world.client.get("/api/v1/audit-logs").status_code == 401
    assert_untouched(world, approval_id)


@pytest.mark.parametrize("who", ["agent", "agent2", "admin"])
def test_roles_without_review_permission_are_refused_and_audited(world, who):
    approval_id = world.pending()
    assert world.decide(approval_id, who=who).status_code == 403
    assert_untouched(world, approval_id)
    [denied] = world.audit("access")
    assert denied.actor_id == world.users[who].id


def test_permission_is_checked_per_action(world):
    refund, cancel = world.pending(), world.pending(action="cancel_order")
    world.sql(
        "DELETE FROM role_permissions "
        "WHERE role_name = 'reviewer' AND permission_name = 'approvals.decide.refund'"
    )
    assert world.decide(refund).status_code == 403
    assert reasons(world) == ["missing_action_permission"]
    assert world.decide(cancel).status_code == 200


def test_large_refunds_need_a_manager(world):
    approval_id = world.pending(amount="100.01")
    assert world.decide(approval_id).status_code == 403
    assert_untouched(world, approval_id)
    assert world.decide(approval_id, who="manager").status_code == 200


def test_reviewer_limit_is_inclusive(world):
    assert world.decide(world.pending(amount="100.00")).status_code == 200


def test_nobody_can_approve_their_own_request(world):
    approval_id = world.pending(who="manager")
    assert world.decide(approval_id, who="manager").status_code == 403
    assert_untouched(world, approval_id)
    assert reasons(world) == ["self_review"]
    assert world.decide(approval_id, who="manager2").status_code == 200


def test_role_change_applies_to_tokens_already_issued(world):
    approval_id = world.pending()
    world.auth("reviewer")
    world.sql(
        "UPDATE user_roles SET role_name = 'agent' WHERE user_id = :u",
        u=world.users["reviewer"].id,
    )
    assert world.decide(approval_id).status_code == 403


# --- What can be requested ----------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        {"action": "delete_customer"},
        {"action": "__import__('os').system('id')"},
        {"amount": "0"},
        {"amount": "-5"},
        {"amount": "10.001"},
        {"amount": "NaN"},
        {"amount": "5000.01"},
        {"currency": "XYZ"},
        {"order_reference": "ORD-1001; DROP TABLE users"},
        {"order_reference": "ORD-1002"},  # exists, but on another ticket
        {"reason": "bad\x00text"},
        {"unexpected": "field"},
    ],
)
def test_invalid_actions_are_refused(world, bad):
    assert world.request_action(**bad).status_code == 422
    assert world.sql("SELECT count(*) FROM approval_requests") == [(0,)]


def test_ticket_without_an_order_cannot_be_refunded(world):
    """No order number must never fall back to some other order."""
    assert world.request_action(ticket=2, order_reference="ORD-1001").status_code == 422


def test_reviewer_role_cannot_create_requests(world):
    assert world.request_action(who="reviewer").status_code == 403


# --- What can be decided ------------------------------------------------------------------


def test_unknown_approval_cannot_be_executed(world):
    assert world.decide(uuid.uuid4()).status_code == 404
    assert world.adapter.calls == []


@pytest.mark.parametrize(
    "extra", [{"action": "refund"}, {"order_id": "FAKE-0000"}, {"arguments": {"amount": "9999"}}]
)
def test_reviewer_cannot_supply_or_change_the_action(world, extra):
    approval_id = world.pending()
    assert world.decide(approval_id, **extra).status_code == 422
    assert_untouched(world, approval_id)


@pytest.mark.parametrize(
    "tamper",
    [
        """arguments = jsonb_set(arguments, '{amount}', '"99.00"')""",
        "arguments = '{}'",
        "action = 'cancel_order'",
        "order_reference = 'ORD-1002'",
        "expires_at = expires_at + interval '1 day'",
        "requested_by_id = (SELECT id FROM users WHERE email = 'agent2@example.com')",
        "ticket_id = (SELECT id FROM tickets WHERE order_reference = 'ORD-1002')",
    ],
)
def test_rows_altered_in_the_database_are_refused(world, tamper):
    approval_id = world.pending()
    world.sql(f"UPDATE approval_requests SET {tamper} WHERE id = :i", i=approval_id)
    r = world.decide(approval_id)
    assert r.status_code == 409 and "integrity" in r.json()["error"]["message"]
    assert_untouched(world, approval_id)
    assert reasons(world) == ["integrity_check_failed"]


def test_expired_request_cannot_be_approved(world, monkeypatch):
    approval_id = world.pending()
    world.auth("reviewer")
    from datetime import timedelta

    from app.services import approvals

    real = approvals.utcnow
    later = timedelta(minutes=world.settings.approval_ttl_minutes)
    monkeypatch.setattr(approvals, "utcnow", lambda: real() + later)
    assert world.decide(approval_id).status_code == 410
    assert world.decide(approval_id).status_code == 410
    assert world.adapter.calls == []
    assert reasons(world) == ["expired", "not_pending"]
    # The lapsed request does not block a fresh one.
    assert world.request_action().status_code == 201


# --- Duplicates ---------------------------------------------------------------------------


def test_second_decision_is_refused(world):
    approval_id = world.pending()
    assert world.decide(approval_id).status_code == 200
    assert world.decide(approval_id).status_code == 409
    assert world.decide(approval_id, who="manager", decision="reject").status_code == 409
    assert len(world.adapter.calls) == 1


def test_duplicate_request_is_refused_while_pending_and_after_execution(world):
    approval_id = world.pending()
    assert world.request_action(who="agent2", amount="60.00").status_code == 409
    world.decide(approval_id)
    assert world.request_action().status_code == 409


def test_rejected_request_can_be_raised_again(world):
    assert world.decide(world.pending(), decision="reject").status_code == 200
    assert world.request_action().status_code == 201


def _race(n, call):
    barrier = Barrier(n)

    def run(i):
        barrier.wait()
        return call(i).status_code

    with ThreadPoolExecutor(n) as pool:
        return sorted(pool.map(run, range(n)))


def test_simultaneous_approvals_execute_once(world):
    approval_id = world.pending()
    people = ["reviewer", "manager", "manager2"]
    for who in people:
        world.auth(who)
    codes = _race(9, lambda i: world.decide(approval_id, who=people[i % 3]))
    assert codes == [200] + [409] * 8
    assert len(world.adapter.calls) == 1
    assert world.sql("SELECT count(*) FROM business_operations") == [(1,)]


def test_approval_waits_for_a_rejection_in_progress(world):
    """An approval that overlaps a rejection must see it, not overwrite it and execute."""
    approval_id = world.pending()
    world.auth("reviewer")
    waiting = "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
    with world.sessions() as other, ThreadPoolExecutor(1) as pool:
        other.execute(
            text(
                "UPDATE approval_requests SET status = 'rejected', decided_at = now(), "
                "reviewer_id = :r WHERE id = :i"
            ),
            {"r": world.users["manager"].id, "i": approval_id},
        )
        response = pool.submit(world.decide, approval_id)
        deadline = time.monotonic() + 10
        while world.sql(waiting) == [(0,)] and time.monotonic() < deadline:
            time.sleep(0.02)
        other.commit()
        assert response.result().status_code == 409
    assert world.adapter.calls == []


def test_simultaneous_requests_create_one(world):
    world.auth("agent"), world.auth("agent2")
    codes = _race(8, lambda i: world.request_action(who=["agent", "agent2"][i % 2]))
    assert codes == [201] + [409] * 7


# --- Execution ----------------------------------------------------------------------------


def test_approval_runs_the_stored_action_and_is_labelled_simulated(world):
    approval_id = world.pending()
    body = world.decide(approval_id, note="receipt checked").json()
    assert (body["status"], body["reviewer_id"], body["decision_note"]) == (
        "approved",
        str(world.users["reviewer"].id),
        "receipt checked",
    )
    op = body["operation"]
    assert (op["mode"], op["status"]) == ("demo", "simulated")
    assert "No money was refunded" in op["detail"]

    [(action, arguments, key)] = world.adapter.calls
    assert (action, arguments["amount"], arguments["order_reference"], key) == (
        "refund",
        "50.00",
        "ORD-1001",
        approval_id,
    )
    [decided] = world.audit("approval.decide")
    assert decided.actor_id == world.users["reviewer"].id and decided.request_id
    assert [a.outcome for a in world.audit("operation.execute")] == ["simulated"]


def test_cancellation_runs_a_cancellation_and_not_a_refund(world):
    op = world.decide(world.pending(action="cancel_order")).json()["operation"]
    assert world.adapter.calls[0][0] == "cancel_order"
    assert "No order was cancelled" in op["detail"]


def test_rejection_executes_nothing(world):
    body = world.decide(world.pending(), decision="reject").json()
    assert body["status"] == "rejected" and body["operation"] is None
    assert world.adapter.calls == []


def _raise(exc):
    def behaviour():
        raise exc

    return behaviour


def test_timeout_is_unknown_and_blocks_a_retry(world):
    """After a timeout the money may have moved, so a second refund must not be possible."""
    world.adapter.behaviour = _raise(TimeoutError("slow provider"))
    op = world.decide(world.pending()).json()["operation"]
    assert op["status"] == "unknown" and op["completed_at"] is None
    assert "slow provider" not in op["detail"]
    assert world.request_action().status_code == 409


def test_definite_failure_is_failed_and_allows_a_new_request(world):
    world.adapter.behaviour = _raise(OperationRejected("order already shipped"))
    assert world.decide(world.pending()).json()["operation"]["status"] == "failed"
    assert world.request_action().status_code == 201


def test_demo_mode_can_never_record_a_confirmed_result(world):
    world.adapter.behaviour = lambda: OperationResult(OperationStatus.CONFIRMED, "done!")
    op = world.decide(world.pending()).json()["operation"]
    assert op["status"] == "unknown" and "done!" not in op["detail"]
    with pytest.raises(IntegrityError, match="demo_never_confirmed"):
        world.sql("UPDATE business_operations SET status = 'confirmed'")


# --- Visibility and audit -----------------------------------------------------------------


def test_agents_see_only_their_own_requests(world):
    approval_id = world.pending()
    url = "/api/v1/approvals"

    def visible(who):
        return len(world.client.get(url, headers=world.auth(who)).json())

    assert (visible("agent"), visible("agent2"), visible("reviewer")) == (1, 0, 1)
    r = world.client.get(f"{url}/{approval_id}", headers=world.auth("agent2"))
    assert r.status_code == 404


@pytest.mark.parametrize(
    "statement",
    ["UPDATE audit_logs SET outcome = 'success'", "DELETE FROM audit_logs", "TRUNCATE audit_logs"],
)
def test_audit_log_is_append_only(world, statement):
    world.pending()
    with pytest.raises(DBAPIError, match="append-only"):
        world.sql(statement)


def test_audit_log_access(world):
    world.pending()
    url = "/api/v1/audit-logs"
    assert world.client.get(url, headers=world.auth("agent")).status_code == 403
    r = world.client.get(url, headers=world.auth("admin"), params={"event": "approval.request"})
    assert [e["outcome"] for e in r.json()] == ["success"]
