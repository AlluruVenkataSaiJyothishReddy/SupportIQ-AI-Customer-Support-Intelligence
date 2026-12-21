import pytest

from app.integrations.base import OperationRejected
from app.models import Customer
from tests.integration.test_dashboard import get
from tests.integration.test_reports import export, report

URL = "/api/v1/approvals/figures"


def figures(world, who="manager", **params):
    return get(world, who=who, url=URL, **params)


def test_figures_match_a_hand_calculation(world):
    world.decide(world.pending(amount="30.00"), decision="approve")
    world.decide(world.pending(ticket=1, amount="20.00"), decision="reject")
    world.pending(ticket=1, amount="10.00")
    f = figures(world)
    now = [f[k] for k in ("waiting", "waiting_for_you", "unsettled")]
    assert now == [1, 1, 0]
    period = ("requested", "requested_by_ai", "approved", "rejected", "expired")
    assert [f[k] for k in period] == [3, 0, 1, 1, 0]
    assert f["median_decision_minutes"] < 1
    # The rejected and the waiting refund are not money paid back.
    assert f["refunds"] == [{"mode": "demo", "currency": "USD", "count": 1, "amount": "30.00"}]

    world.sql("UPDATE approval_requests SET created_at = now() - interval '40 days'")
    f = figures(world, range="30d")
    assert (f["requested"], f["refunds"], f["median_decision_minutes"]) == (0, [], None)
    assert f["waiting"] == 1  # waiting now, whenever it was asked


def test_failed_and_unclear_refunds_are_not_counted_as_paid(world):
    def reject():
        raise OperationRejected("card closed")

    def vanish():
        raise TimeoutError

    world.adapter.behaviour = reject
    world.decide(world.pending())
    world.adapter.behaviour = vanish
    world.decide(world.pending(ticket=1))
    f = figures(world)
    assert (f["approved"], f["refunds"], f["unsettled"]) == (2, [], 1)
    rows, _ = report(world, "approvals")
    assert [r["Result"] for r in rows] == ["unknown", "failed"]


@pytest.mark.parametrize("first", ["figures", "report"])
def test_overdue_requests_count_as_expired(world, first):
    world.pending()
    world.sql("UPDATE approval_requests SET expires_at = now() - interval '1 minute'")
    # Whichever is opened first has to notice.
    if first == "figures":
        f = figures(world)
        assert (f["waiting"], f["waiting_for_you"], f["expired"]) == (0, 0, 1)
    else:
        [row], _ = report(world, "approvals")
        assert row["Status"] == "expired"


def test_waiting_for_you_counts_only_what_you_may_decide(world):
    world.pending(who="manager", amount="500.00")  # above a reviewer's limit
    world.pending(who="agent", ticket=1)
    waiting = {w: figures(world, w)["waiting_for_you"] for w in ("manager", "reviewer", "manager2")}
    assert waiting == {"manager": 1, "reviewer": 1, "manager2": 2}
    assert figures(world, "admin")["waiting_for_you"] == 0


def test_agents_get_figures_about_their_own_requests_only(world):
    world.decide(world.pending(who="agent", amount="30.00"))
    world.pending(who="agent2", ticket=1)
    f = figures(world, "agent")
    assert (f["requested"], f["waiting"], len(f["refunds"])) == (1, 0, 1)
    f = figures(world, "agent2")
    assert (f["requested"], f["waiting"], f["refunds"]) == (1, 1, [])
    assert world.client.get(URL).status_code == 401


def test_demo_and_live_requests_are_never_combined(world):
    world.pending()
    with world.sessions() as db:
        customer = Customer(name="Demo", email="demo@example.com", is_demo=True)
        db.add(customer)
        db.commit()
        demo_id = customer.id
    world.sql(
        "UPDATE tickets SET is_demo = true, customer_id = :c WHERE id = :t",
        c=demo_id,
        t=world.tickets[0].id,
    )
    world.pending(ticket=1)
    for dataset in ("live", "demo"):
        assert figures(world, dataset=dataset)["requested"] == 1
        rows, _ = report(world, "approvals", dataset=dataset)
        assert len(rows) == 1


def test_approvals_report_shows_who_asked_and_who_decided(world):
    world.decide(world.pending(reason="=1+1 charged twice"), note="@checked")
    [row], _ = report(world, "approvals")
    assert (row["Action"], row["Amount"], row["Currency"]) == ("refund", "50.00", "USD")
    assert (row["Requested by"], row["Proposed by AI"]) == ("agent", "no")
    assert (row["Status"], row["Decided by"]) == ("approved", "reviewer")
    assert (row["Result"], row["Order system"]) == ("simulated", "demo")
    _, [row] = export(world, "approvals")
    assert (row["Reason"], row["Note"]) == ("'=1+1 charged twice", "'@checked")
