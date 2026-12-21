"""Demo, sandbox and production must never be confused, and unclear results must be settled
without ever repeating an operation."""

import json
import socket
import threading
import time
from decimal import Decimal

import httpx
import pytest
import uvicorn

from app.core.config import OperationsMode
from app.integrations.base import OperationRejected, OperationResult, Order, ProviderUnavailable
from app.integrations.demo import DEMO_CUSTOMER_EMAIL
from app.integrations.sandbox import SandboxAdapter
from app.models import ActionType, Customer, OperationStatus, Ticket
from sandbox.server import create_app as create_sandbox

KEY = "sandbox-test-key"
REFUND = {"action": "refund", "order_reference": "ORD-90001", "amount": "10.00", "reason": "test"}


@pytest.fixture
def sandbox_url(tmp_path):
    app = create_sandbox(str(tmp_path / "s.sqlite"), KEY, slow_seconds=1.5)
    sock = socket.create_server(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield f"http://127.0.0.1:{sock.getsockname()[1]}/"
    server.should_exit = True
    thread.join(5)


def connect(url, key=KEY, transport=None):
    return SandboxAdapter(base_url=url, api_key=key, timeout_seconds=0.7, transport=transport)


@pytest.fixture
def sandbox_world(world, sandbox_url):
    """The normal test world, but connected to the sandbox server and its orders."""
    world.client.app.state.adapter = world.adapter = connect(sandbox_url)
    with world.sessions() as db:
        customer = Customer(name="Demo", email=DEMO_CUSTOMER_EMAIL, is_demo=True)
        world.tickets = [
            Ticket(customer=customer, subject="t", order_reference=f"ORD-9000{n}", is_demo=True)
            for n in (1, 2, 3)
        ]
        db.add_all(world.tickets)
        db.commit()
    return world


def order(world, ticket=0, who="agent"):
    return world.client.get(
        f"/api/v1/tickets/{world.tickets[ticket].id}/order", headers=world.auth(who)
    )


def settle(world, operation_id, action="check", who="manager", **body):
    return world.client.post(
        f"/api/v1/operations/{operation_id}/{action}", headers=world.auth(who), json=body or None
    )


def make_stale(world):
    world.sql("UPDATE business_operations SET created_at = created_at - interval '1 hour'")


# --- Sandbox, end to end ------------------------------------------------------------------


def test_sandbox_refund_really_changes_the_order_and_is_labelled(sandbox_world):
    w = sandbox_world
    before = order(w).json()
    assert (before["mode"], before["is_real"], before["refundable"]) == ("sandbox", False, "89.99")
    op = w.decide(w.pending(amount="89.99")).json()["operation"]
    assert (op["mode"], op["status"]) == ("sandbox", "confirmed")
    assert "SANDBOX" in op["detail"] and "No real money" in op["detail"]
    assert op["provider_reference"].startswith("SBX-")
    assert Decimal(order(w).json()["refundable"]) == 0


def test_sandbox_cancellation(sandbox_world):
    w = sandbox_world
    op = w.decide(w.pending(ticket=1, action="cancel_order")).json()["operation"]
    assert op["status"] == "confirmed"
    assert order(w, 1).json()["status"] == "cancelled"


def test_timed_out_refund_is_settled_by_asking_not_by_repeating(sandbox_world):
    w = sandbox_world
    op = w.decide(w.pending(ticket=2, amount="20.00")).json()["operation"]
    assert op["status"] == "unknown"
    settled = settle(w, op["id"])
    assert settled.status_code == 200
    assert settled.json()["status"] == "confirmed"
    assert settled.json()["resolved_by_id"] == str(w.users["manager"].id)
    assert order(w, 2).json()["refundable"] == "14.50"  # refunded once
    assert settle(w, op["id"]).status_code == 409


def test_provider_declines_when_the_order_changed_after_the_request(sandbox_world, sandbox_url):
    w = sandbox_world
    approval_id = w.pending(amount="50.00")
    connect(sandbox_url).execute(ActionType.REFUND, {**REFUND, "amount": "60.00"}, "elsewhere-1")
    op = w.decide(approval_id).json()["operation"]
    assert op["status"] == "failed" and "amount_not_refundable" in op["detail"]


def test_sandbox_runs_an_idempotency_key_once(sandbox_url):
    adapter = connect(sandbox_url)
    first = adapter.execute(ActionType.REFUND, REFUND, "same-key-1")
    assert adapter.execute(ActionType.REFUND, REFUND, "same-key-1") == first
    assert adapter.get_order("ORD-90001").refundable == Decimal("79.99")
    with pytest.raises(RuntimeError):
        adapter.execute(ActionType.REFUND, {**REFUND, "amount": "11.00"}, "same-key-1")


def test_wrong_sandbox_key_sends_nothing(sandbox_url):
    adapter = connect(sandbox_url, key="wrong")
    with pytest.raises(OperationRejected):
        adapter.execute(ActionType.REFUND, REFUND, "some-key-1")
    with pytest.raises(ProviderUnavailable):
        adapter.get_order("ORD-90001")
    assert connect(sandbox_url).get_order("ORD-90001").refundable == Decimal("89.99")


# --- The sandbox adapter distrusts its provider -------------------------------------------


def fake_provider(reply, environment="sandbox", posts=None):
    def handle(request):
        if request.url.path.endswith("/environment"):
            return httpx.Response(200, json={"environment": environment})
        if posts is not None:
            posts.append(request)
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)

    return connect("https://shop.example.com/", transport=httpx.MockTransport(handle))


def operation_reply(**changes):
    return {
        "environment": "sandbox",
        "id": "SBX-1",
        "idempotency_key": "key-12345",
        "action": "refund",
        "order_reference": "ORD-90001",
        "amount": "10.00",
        "status": "succeeded",
        "reason": None,
    } | changes


def test_a_production_server_is_never_sent_a_sandbox_operation():
    posts = []
    adapter = fake_provider(operation_reply(), environment="production", posts=posts)
    with pytest.raises(OperationRejected, match="not a sandbox"):
        adapter.execute(ActionType.REFUND, REFUND, "key-12345")
    assert posts == []


def test_matching_reply_is_accepted():
    """Guards the next test: only the listed change makes each reply unacceptable."""
    result = fake_provider(operation_reply()).execute(ActionType.REFUND, REFUND, "key-12345")
    assert result.status is OperationStatus.CONFIRMED


@pytest.mark.parametrize(
    "reply",
    [
        operation_reply(environment="production"),
        operation_reply(idempotency_key="another-key"),
        operation_reply(action="cancel_order"),
        operation_reply(order_reference="ORD-90002"),
        operation_reply(amount="99.00"),
        operation_reply(status="ok"),
        {"success": True},
        httpx.Response(200, text="<html>OK</html>"),
        httpx.Response(500, json=operation_reply()),
        httpx.Response(302, headers={"location": "/"}),
    ],
)
def test_replies_that_do_not_match_are_never_a_success(reply):
    """These surface as errors, which the approval service records as UNKNOWN."""
    with pytest.raises((RuntimeError, ValueError)):
        fake_provider(reply).execute(ActionType.REFUND, REFUND, "key-12345")


def test_only_a_genuine_not_found_answer_counts_as_not_found():
    genuine = httpx.Response(404, json={"environment": "sandbox", "error": "not_found"})
    assert fake_provider(genuine).find_operation("key-12345") is None
    for body in (json.dumps({"detail": "Not Found"}), "<html>", ""):
        with pytest.raises(ProviderUnavailable):
            fake_provider(httpx.Response(404, text=body)).find_operation("key-12345")


# --- Modes never mix ----------------------------------------------------------------------


@pytest.mark.parametrize("mode", [OperationsMode.SANDBOX, OperationsMode.PRODUCTION])
def test_demo_approval_cannot_execute_after_switching_mode(world, mode):
    approval_id = world.pending()
    world.adapter.mode = mode
    r = world.decide(approval_id)
    assert r.status_code == 409 and "demo mode" in r.json()["error"]["message"]
    assert world.adapter.calls == []


def test_changing_the_stored_mode_breaks_the_signature(world):
    approval_id = world.pending()
    world.sql("UPDATE approval_requests SET mode = 'production'")
    world.adapter.mode = OperationsMode.PRODUCTION
    assert "integrity" in world.decide(approval_id).json()["error"]["message"]
    assert world.adapter.calls == []


def test_demo_tickets_cannot_reach_production(world):
    world.adapter.mode = OperationsMode.PRODUCTION
    world.sql("UPDATE customers SET is_demo = true")
    assert world.request_action().status_code == 422
    assert world.audit("approval.request")[0].detail["reason"] == "demo_ticket_in_production"


def test_a_simulated_result_is_never_accepted_outside_demo(world):
    world.adapter.mode = OperationsMode.PRODUCTION
    world.adapter.behaviour = lambda: OperationResult(OperationStatus.SIMULATED, "pretend")
    assert world.decide(world.pending()).json()["operation"]["status"] == "unknown"


def test_a_demo_run_does_not_block_the_sandbox(world):
    world.decide(world.pending())
    assert world.request_action().status_code == 409
    world.adapter.mode = OperationsMode.SANDBOX
    assert world.request_action().status_code == 201


# --- Order checks before a request is accepted --------------------------------------------


def change_order(world, **changes):
    current = world.adapter.get_order("ORD-1001")
    world.adapter._orders["ORD-1001"] = Order(**(vars(current) | changes))


@pytest.mark.parametrize(
    ("changes", "action", "reason"),
    [
        ({"customer_email": "other@example.com"}, "refund", "order_not_found"),
        ({"refundable": Decimal("49.99")}, "refund", "amount_over_refundable"),
        ({"currency": "EUR"}, "refund", "wrong_currency"),
        ({"can_cancel": False}, "cancel_order", "not_cancellable"),
    ],
)
def test_requests_must_fit_the_real_order(world, changes, action, reason):
    change_order(world, **changes)
    assert world.request_action(action=action).status_code == 422
    assert world.audit("approval.request")[0].detail["reason"] == reason


def test_order_status_endpoint(world):
    assert order(world).json()["status"] == "processing"
    assert order(world, ticket=2).status_code == 404  # no order number, so no guess
    assert order(world, who="admin").status_code == 403
    change_order(world, customer_email="other@example.com")
    assert order(world).status_code == 404


def test_unavailable_order_system_refuses_the_request(world, monkeypatch):
    def fail(reference):
        raise ProviderUnavailable

    monkeypatch.setattr(world.adapter, "get_order", fail)
    assert order(world).status_code == 503
    assert world.request_action().status_code == 503


# --- Settling unclear operations ----------------------------------------------------------


@pytest.fixture
def unknown(world):
    def timeout():
        raise TimeoutError

    world.adapter.behaviour = timeout
    return world.decide(world.pending()).json()["operation"]["id"]


def test_no_record_means_failed_only_once_enough_time_has_passed(world, unknown):
    assert settle(world, unknown).status_code == 409
    make_stale(world)
    assert settle(world, unknown).json()["status"] == "failed"
    assert world.request_action().status_code == 201
    assert len(world.adapter.calls) == 1


def test_interrupted_operation_can_be_settled_once_stale(world, unknown):
    """As if the server had stopped between saving the operation and calling the provider."""
    world.sql("UPDATE business_operations SET status = 'pending'")
    assert settle(world, unknown).status_code == 409
    assert (
        settle(world, unknown, "resolve", outcome="failed", evidence="checked the logs").status_code
        == 409
    )
    make_stale(world)
    assert settle(world, unknown).json()["status"] == "failed"


@pytest.mark.parametrize("answer", [ProviderUnavailable(), OperationStatus.UNKNOWN])
def test_provider_without_an_answer_leaves_it_unknown(world, unknown, monkeypatch, answer):
    def find(key):
        if isinstance(answer, Exception):
            raise answer
        return OperationResult(answer, "still processing")

    monkeypatch.setattr(world.adapter, "find_operation", find)
    make_stale(world)
    assert settle(world, unknown).status_code in (409, 503)
    assert world.sql("SELECT status FROM business_operations") == [("unknown",)]


def test_operation_from_another_mode_is_not_looked_up(world, unknown):
    make_stale(world)
    world.adapter.mode = OperationsMode.SANDBOX
    assert settle(world, unknown).status_code == 409


def test_manual_resolution_needs_evidence_and_an_uninvolved_manager(world, unknown):
    good = {"outcome": "failed", "evidence": "Provider dashboard shows no refund"}
    assert settle(world, unknown, "resolve", who="reviewer", **good).status_code == 403
    assert settle(world, unknown, "resolve", outcome="failed", evidence="ok").status_code == 422
    assert settle(world, unknown, "resolve", outcome="simulated").status_code == 422
    body = settle(world, unknown, "resolve", **good).json()
    assert body["status"] == "failed" and "Provider dashboard" in body["detail"]
    [entry] = world.audit("operation.resolve")
    assert entry.actor_id == world.users["manager"].id and entry.detail["method"] == "manual"


def test_the_approver_cannot_resolve_it_by_hand(world):
    def timeout():
        raise TimeoutError

    world.adapter.behaviour = timeout
    op = world.decide(world.pending(), who="manager").json()["operation"]["id"]
    good = {"outcome": "failed", "evidence": "Provider dashboard shows no refund"}
    assert settle(world, op, "resolve", **good).status_code == 403
    assert settle(world, op, "resolve", who="manager2", **good).status_code == 200


def test_demo_operation_cannot_be_confirmed_by_hand(world, unknown):
    r = settle(world, unknown, "resolve", outcome="confirmed", evidence="I promise it worked")
    assert r.status_code == 409
    assert world.sql("SELECT status FROM business_operations") == [("unknown",)]


def test_operations_list(world, unknown):
    url = "/api/v1/operations"
    r = world.client.get(url, headers=world.auth("manager"), params={"status": "unknown"})
    assert [o["id"] for o in r.json()] == [unknown]
    assert world.client.get(url, headers=world.auth("agent")).status_code == 403
    assert world.client.get(url).status_code == 401
