import csv
import io

import pytest

from tests.integration.test_dashboard import get, history  # noqa: F401 - a fixture

KINDS = ("tickets", "satisfaction", "ai", "resolution", "approvals")


def export(world, kind, **params):
    r = world.client.get(
        f"/api/v1/reports/{kind}",
        headers=world.auth("manager"),
        params={"format": "csv"} | params,
    )
    assert r.status_code == 200, r.text
    assert r.text.startswith("\ufeff")
    return r, list(csv.DictReader(io.StringIO(r.text.removeprefix("\ufeff"))))


def report(world, kind, **params):
    r = get(world, url=f"/api/v1/reports/{kind}", range="30d", **params)
    return [dict(zip(r["columns"], row, strict=True)) for row in r["rows"]], r


def test_reports_match_a_hand_calculation(history):  # noqa: F811
    rows, meta = report(history, "tickets")
    assert (len(rows), meta["total"], meta["dataset"]) == (4, 4, "live")
    assert rows[0]["First reply (minutes)"] == 1 and rows[0]["Resolved in (minutes)"] == 120
    assert rows[3]["Resolved in (minutes)"] is None and rows[3]["Assignee"] == "agent2"

    rows, _ = report(history, "satisfaction")
    assert sum(r["Ratings"] for r in rows) == 3
    rows, _ = report(history, "ai")
    assert (sum(r["Resolved"] for r in rows), sum(r["Resolved by AI"] for r in rows)) == (3, 2)
    assert sum(r["Handed to a person by AI"] for r in rows) == 0

    rows, _ = report(history, "resolution")
    billing = next(r for r in rows if r["Category"] == "billing")
    assert (billing["Opened"], billing["Resolved"], billing["Resolved (%)"]) == (3, 2, 66.7)
    assert billing["Median time to resolve (hours)"] == 2

    rows, _ = report(history, "tickets", dataset="demo")
    assert len(rows) == 2


def test_export_is_labelled_on_every_row_and_audited(history):  # noqa: F811
    r, rows = export(history, "tickets", range="30d", dataset="demo")
    assert len(rows) == 2 and {row["Data"] for row in rows} == {"DEMO - invented"}
    assert 'filename="supportiq-tickets-30d-demo.csv"' in r.headers["content-disposition"]
    _, rows = export(history, "tickets", range="30d", dataset="live")
    assert {row["Data"] for row in rows} == {"live"}
    entries = history.audit("report.export")
    assert [e.detail["rows"] for e in entries] == [2, 4]
    assert entries[0].actor_id == history.users["manager"].id


@pytest.mark.parametrize("text", ['=HYPERLINK("http://x")', "+1", "-1", "@SUM(A1)", "\t=1"])
def test_exported_text_cannot_run_as_a_spreadsheet_formula(world, text):
    world.sql("UPDATE tickets SET subject = :s", s=text)
    _, rows = export(world, "tickets", dataset="live")
    assert {row["Subject"] for row in rows} == {f"'{text}"}


@pytest.mark.parametrize("kind", KINDS)
def test_reports_need_permission(world, kind):
    url = f"/api/v1/reports/{kind}"
    assert world.client.get(url).status_code == 401
    for who in ("agent", "reviewer"):
        assert world.client.get(url, headers=world.auth(who)).status_code == 403
    assert get(world, who="admin", url=url, dataset="demo")["rows"] == []


def test_only_hand_overs_by_ai_count_as_ai_hand_overs(history):  # noqa: F811
    history.sql(
        "INSERT INTO ticket_events (id, ticket_id, actor_kind, event, detail) "
        "SELECT gen_random_uuid(), id, 'ai', 'escalated', '{}' FROM tickets"
    )
    for dataset, tickets in (("live", 5), ("demo", 2)):
        rows, _ = report(history, "ai", dataset=dataset)
        # Today has hand-overs but no resolved ticket, and must still get a row.
        assert rows[-1]["Handed to a person by AI"] == tickets
        assert (rows[-1]["Resolved"], rows[-1]["AI share (%)"]) == (0, None)


def test_sentiment_matches_a_hand_calculation(history):  # noqa: F811
    s = get(history, url="/api/v1/analytics/sentiment", range="30d")
    assert (s["dataset"], s["assessed"], s["not_assessed"]) == ("live", 4, 0)
    totals = {k: sum(p[k] for p in s["points"]) for k in ("positive", "neutral", "negative")}
    assert totals == {"positive": 0, "neutral": 3, "negative": 1}
    billing = next(c for c in s["categories"] if c["category"] == "billing")
    assert (billing["neutral"], billing["negative"]) == (2, 1)
    [risk] = s["risk_customers"]
    assert risk["name"] == "Live"
    counts = ("open_tickets", "negative_tickets", "urgent_open", "escalated_open")
    assert [risk[k] for k in counts] == [1, 1, 1, 1]

    history.sql("UPDATE tickets SET sentiment = NULL")
    s = get(history, url="/api/v1/analytics/sentiment", range="30d")
    assert (s["assessed"], s["not_assessed"]) == (0, 4)


def test_a_customer_with_only_resolved_problems_is_not_at_risk(history):  # noqa: F811
    history.sql(
        "UPDATE tickets SET status = 'resolved', resolved_at = now(), resolved_by = 'human' "
        "WHERE status <> 'resolved'"
    )
    assert get(history, url="/api/v1/analytics/sentiment")["risk_customers"] == []


def test_agent_report_hides_names_from_colleagues(history):  # noqa: F811
    url = "/api/v1/analytics/agents"
    r = get(history, url=url, range="30d")
    assert {a["name"]: (a["handled"], a["resolved"]) for a in r["agents"]} == {
        "agent": (1, 1),
        "agent2": (1, 0),
    }
    assert (r["ai"]["resolved"], r["team"]["resolved"]) == (2, 1)
    r = get(history, who="agent", url=url, range="30d")
    assert (r["agents"], r["agent_names_visible"]) == ([], False)


def test_default_dataset_is_live_once_there_is_live_data(world):
    assert get(world, url="/api/v1/datasets") == {"default": "live"}
    world.sql("DELETE FROM tickets")
    assert get(world, url="/api/v1/datasets") == {"default": "demo"}
