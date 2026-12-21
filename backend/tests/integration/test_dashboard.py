from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.security import utcnow
from app.models import Conversation, Customer, Ticket, TicketEvent
from app.services import analytics
from app.services.analytics import Range, window_for

URL = "/api/v1/analytics/overview"


def get(world, who="manager", url=URL, **params):
    r = world.client.get(url, headers=world.auth(who), params=params)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def history(world):
    """Known tickets, so each figure can be worked out by hand. Two are demo, five are live."""
    now = utcnow()
    world.sql("DELETE FROM tickets")
    agent, other = world.users["agent"].id, world.users["agent2"].id

    def ticket(customer, days_ago, reply, resolved_by=None, csat=None, **fields):
        created = now - timedelta(days=days_ago)
        done = created + timedelta(hours=2) if resolved_by else None
        t = Ticket(
            customer=customer,
            subject="s",
            created_at=created,
            first_response_at=created + timedelta(minutes=reply) if reply else None,
            resolved_at=done,
            resolved_by=resolved_by,
            status="resolved" if resolved_by else "open",
            csat_score=csat,
            **{"sentiment": "neutral", "category": "billing"} | fields,
        )
        t.events = [TicketEvent(actor_kind="system", event="created")]
        return t

    ai = {"ai_involvement": "handled"}
    with world.sessions() as db:
        live = Customer(name="Live", email="live@example.com")
        demo = Customer(name="Demo", email="demo@example.com", is_demo=True)
        rows = [
            ticket(live, 1, 1, "ai", 5, **ai),
            ticket(live, 2, 3, "ai", 2, sentiment="negative", **ai),
            ticket(live, 3, 60, "human", 4, assignee_id=agent, category="technical"),
            ticket(live, 4, 40, None, assignee_id=other, priority="urgent"),
            ticket(live, 45, 100, "human", 1, assignee_id=agent),  # the previous 30 days
            ticket(demo, 1, 500, "human", 1, assignee_id=agent),
            ticket(demo, 1, None),
        ]
        rows[3].status = "escalated"
        rows[3].events.append(TicketEvent(actor_kind="system", event="escalated"))
        db.add_all(rows)
        db.flush()
        for t in rows:
            kind = "ai" if t.ai_involvement == "handled" else "human"
            db.add(
                Conversation(
                    customer=t.customer, ticket_id=t.id, handled_by=kind, created_at=t.created_at
                )
            )
        db.commit()
    return world


def test_figures_match_a_hand_calculation(history, monkeypatch):
    monkeypatch.setattr(analytics, "MIN_COMPARISON_SAMPLE", 1)
    o = get(history, range="30d")
    assert o["dataset"] == "live"
    # Ratings 5, 2 and 4: two of three are good. The period before had one rating, of 1.
    assert o["satisfaction"] == {"value": 66.7, "change": 66.7, "sample": 3}
    assert o["ai_resolution"] == {"value": 66.7, "change": 66.7, "sample": 3}
    # (1 + 3 + 60 + 40) / 4 minutes, against 100 before.
    assert o["first_reply_minutes"] == {"value": 26.0, "change": -74.0, "sample": 4}
    assert (o["backlog"], o["backlog_high_priority"]) == (1, 1)

    health = o["health"]
    assert health["parts"] == {"satisfaction": 66.7, "sentiment": 75.0, "no_escalation": 75.0}
    assert health["score"] == round(10 * (0.5 * 66.7 + 0.3 * 75 + 0.2 * 75))
    assert sum(health["weights"].values()) == pytest.approx(1)
    assert (health["open_tickets"], health["at_risk"]) == (1, 1)

    counts = {c["category"]: c["count"] for c in o["categories"]}
    assert counts == {
        "billing": 3,
        "technical": 1,
        "feature_request": 0,
        "account": 0,
        "other": 0,
    }
    points = o["conversations"]
    assert len(points) == 30
    assert (sum(p["ai"] for p in points), sum(p["human"] for p in points)) == (2, 2)
    assert o["ai"]["resolution_rate"] == 100 and o["ai"]["first_reply_minutes"] == 2
    assert (o["team"]["handled"], o["team"]["resolution_rate"]) == (2, 50)


def test_no_change_is_claimed_from_too_little_data(history):
    metric = get(history, range="30d")["satisfaction"]
    assert (metric["value"], metric["change"]) == (66.7, None)


def test_demo_and_live_data_are_never_combined(history):
    demo = get(history, range="30d", dataset="demo")
    assert demo["dataset"] == "demo"
    assert demo["satisfaction"] == {"value": 0, "change": None, "sample": 1}
    assert demo["backlog"] == 1
    assert sum(c["count"] for c in demo["categories"]) == 2

    page = get(history, url="/api/v1/tickets", dataset="demo")
    assert page["total"] == 2 and all(t["is_demo"] for t in page["items"])
    page = get(history, url="/api/v1/tickets")
    assert page["dataset"] == "live" and page["total"] == 5
    times = [t["created_at"] for t in page["items"]]
    assert times == sorted(times, reverse=True)
    assert page["items"][0]["reference"].startswith("TCK-")


def test_nothing_to_measure_is_shown_as_missing_not_zero(world):
    world.sql("DELETE FROM tickets")
    o = get(world)
    assert o["dataset"] == "demo"  # there is no live data yet
    for name in ("satisfaction", "ai_resolution", "first_reply_minutes"):
        assert o[name] == {"value": None, "change": None, "sample": 0}
    assert o["health"]["score"] is None
    assert o["agents"] == [] and o["ai"]["resolution_rate"] is None


def test_only_managers_and_admins_see_results_of_named_agents(history):
    names = [a["name"] for a in get(history, range="30d")["agents"]]
    assert sorted(names) == ["agent", "agent2"]
    for who in ("agent", "reviewer"):
        o = get(history, who=who, range="30d")
        assert o["agents"] == [] and o["agent_names_visible"] is False
        assert o["team"]["handled"] == 2


def test_dashboard_needs_sign_in_and_valid_input(world):
    assert world.client.get(URL).status_code == 401
    assert world.client.get("/api/v1/tickets").status_code == 401
    for params in ({"range": "1y"}, {"dataset": "all"}):
        r = world.client.get(URL, headers=world.auth("agent"), params=params)
        assert r.status_code == 422


@pytest.mark.parametrize(
    ("range_", "now", "start"),
    [
        (Range.DAYS_30, datetime(2026, 3, 1, 9, tzinfo=UTC), date(2026, 1, 31)),
        (Range.WEEKS_13, datetime(2026, 12, 21, 9, tzinfo=UTC), date(2026, 9, 28)),
        (Range.MONTHS_6, datetime(2026, 12, 31, 9, tzinfo=UTC), date(2026, 7, 1)),
        (Range.MONTHS_6, datetime(2026, 3, 31, 9, tzinfo=UTC), date(2025, 10, 1)),
        (Range.MONTHS_12, datetime(2026, 1, 1, 0, tzinfo=UTC), date(2025, 2, 1)),
        (Range.MONTHS_12, datetime(2026, 12, 1, 0, tzinfo=UTC), date(2026, 1, 1)),
    ],
)
def test_periods_start_on_whole_days_weeks_and_months(range_, now, start):
    assert window_for(range_, now).start.date() == start


@pytest.mark.parametrize(("range_", "points"), [("30d", 30), ("13w", 13), ("6m", 6), ("12m", 12)])
def test_every_period_has_a_point(history, range_, points):
    series = get(history, range=range_)["conversations"]
    assert len(series) == points
    assert sum(p["ai"] for p in series) == 2 or range_ == "30d"
