from datetime import timedelta

import pytest

from app.core.security import utcnow
from app.models import Conversation, Customer, Message, Ticket

URL = "/api/v1/tickets"
NEW = {
    "customer_name": "Zoë Lind",
    "customer_email": "Zoe@Example.com",
    "subject": "Parcel arrived damaged",
    "description": "The box was crushed.",
    "category": "other",
    "priority": "high",
}


def call(world, method, path="", who="agent", expect=200, **kwargs):
    r = world.client.request(method, URL + path, headers=world.auth(who), **kwargs)
    assert r.status_code == expect, r.text
    return r.json()


def patch(world, ticket=0, who="agent", expect=200, **changes):
    return call(world, "PATCH", f"/{world.tickets[ticket].id}", who, expect, json=changes)


def escalate(world, ticket=0, who="agent", expect=200):
    path = f"/{world.tickets[ticket].id}/escalate"
    return call(world, "POST", path, who, expect, json={"reason": "wants a manager"})


def reply(world, ticket=0, who="agent", expect=200, body="Looking into it now"):
    path = f"/{world.tickets[ticket].id}/replies"
    return call(world, "POST", path, who, expect, json={"body": body})


def events(ticket):
    return [e["event"] for e in ticket["events"]]


# --- Finding tickets -----------------------------------------------------------------------


def test_search_and_filters(world):
    world.sql("UPDATE tickets SET subject = '100% broken', priority = 'urgent' WHERE subject = 'a'")
    world.sql("UPDATE tickets SET category = 'billing', status = 'escalated' WHERE subject = 'b'")

    def subjects(**params):
        page = call(world, "GET", params=params)
        assert page["total"] == len(page["items"])
        return {t["subject"] for t in page["items"]}

    everything = {"100% broken", "b", "no order"}
    assert subjects() == everything
    assert subjects(search="ORD-1002") == {"b"}
    assert subjects(search="CUSTOMER@example") == everything
    assert subjects(search="100%") == {"100% broken"}  # % is not a wildcard
    assert subjects(search="___") == set()
    assert subjects(priority="urgent") == {"100% broken"}
    assert subjects(category="billing", status="escalated") == {"b"}
    assert subjects(category="billing", status="open") == set()
    assert subjects(dataset="demo") == set()

    reference = call(world, "GET", params={"search": "no order"})["items"][0]["reference"]
    for text in (reference, reference.lower(), reference.removeprefix("TCK-")):
        assert "no order" in subjects(search=text)

    patch(world, 0, "agent", assignee_id=str(world.users["agent"].id))
    assert subjects(assignee_id=str(world.users["agent"].id)) == {"100% broken"}
    patch(world, 0, "agent", status="resolved")
    assert subjects(unresolved=True) == {"b", "no order"}


def test_paging_reaches_every_ticket_once(world):
    pages = [call(world, "GET", params={"limit": 2, "offset": o}) for o in (0, 2)]
    assert [p["total"] for p in pages] == [3, 3]
    assert len({t["id"] for p in pages for t in p["items"]}) == 3
    call(world, "GET", params={"limit": 101}, expect=422)


# --- Creating ------------------------------------------------------------------------------


def test_create_records_a_live_ticket_and_reuses_the_customer(world):
    first = call(world, "POST", expect=201, json=NEW)
    assert (first["is_demo"], first["status"], first["priority"]) == (False, "open", "high")
    assert first["customer_email"] == "zoe@example.com"
    assert events(first) == ["created"] and first["events"][0]["actor"] == "agent"
    second = call(world, "POST", expect=201, json=NEW | {"order_reference": "ORD-7"})
    assert second["customer"]["id"] == first["customer"]["id"]
    assert call(world, "GET")["total"] == 5


@pytest.mark.parametrize(
    "change",
    [
        {"subject": " "},
        {"customer_email": "nobody"},
        {"priority": "apocalyptic"},
        {"order_reference": "'; DROP TABLE tickets"},
        {"is_demo": True},
        {"status": "resolved"},
    ],
)
def test_create_refuses_bad_input(world, change):
    call(world, "POST", expect=422, json=NEW | change)


def test_a_demo_customer_cannot_get_a_live_ticket(world):
    with world.sessions() as db:
        db.add(Customer(name="Invented", email="zoe@example.com", is_demo=True))
        db.commit()
    call(world, "POST", expect=409, json=NEW)
    made = call(world, "POST", expect=201, json=NEW | {"dataset": "demo"})
    assert made["is_demo"] is True


def test_a_real_customer_cannot_get_a_demo_ticket(world):
    call(world, "POST", expect=201, json=NEW)
    call(world, "POST", expect=409, json=NEW | {"dataset": "demo"})


# --- Permissions ---------------------------------------------------------------------------


def test_only_people_who_work_tickets_can_change_them(world):
    for who in ("admin", "reviewer"):
        patch(world, who=who, expect=403, priority="low")
        escalate(world, who=who, expect=403)
        reply(world, who=who, expect=403)
        call(world, "POST", who=who, expect=403, json=NEW)
    path = f"{URL}/{world.tickets[0].id}"
    for method, url in (("GET", URL), ("GET", path), ("PATCH", path), ("POST", URL)):
        assert world.client.request(method, url, json={}).status_code == 401
    detail = call(world, "GET", f"/{world.tickets[0].id}", "reviewer")
    assert (detail["priority"], detail["status"], detail["events"]) == ("medium", "open", [])


def test_agents_take_and_release_tickets_but_only_managers_hand_them_out(world):
    agent, other = (str(world.users[n].id) for n in ("agent", "agent2"))
    patch(world, assignee_id=other, expect=403)
    assert patch(world, assignee_id=agent)["assignee"]["full_name"] == "agent"
    patch(world, who="agent2", assignee_id=other, expect=403)  # no taking from a colleague
    patch(world, who="agent2", assignee_id=None, expect=403)
    assert patch(world, assignee_id=None)["assignee"] is None

    assert patch(world, who="manager", assignee_id=other)["assignee"]["full_name"] == "agent2"
    done = patch(world, who="manager", assignee_id=agent)
    assert events(done) == ["assigned"] * 4
    assert done["events"][-1]["detail"] == {"to": "agent"}


def test_tickets_cannot_be_given_to_people_who_cannot_work_them(world):
    for name in ("reviewer", "admin"):
        patch(world, who="manager", assignee_id=str(world.users[name].id), expect=422)
    world.sql("UPDATE users SET is_active = false WHERE email = 'agent2@example.com'")
    patch(world, who="manager", assignee_id=str(world.users["agent2"].id), expect=422)

    url = "/api/v1/assignable-users"
    r = world.client.get(url, headers=world.auth("manager"), params={"dataset": "live"})
    assert [u["full_name"] for u in r.json()] == ["agent", "manager", "manager2"]
    r = world.client.get(url, headers=world.auth("agent"), params={"dataset": "live"})
    assert r.status_code == 403


def test_a_refused_change_changes_nothing(world):
    other = str(world.users["agent2"].id)
    patch(world, priority="urgent", assignee_id=other, expect=403)
    detail = call(world, "GET", f"/{world.tickets[0].id}")
    assert (detail["priority"], detail["events"]) == ("medium", [])


# --- Working on a ticket -------------------------------------------------------------------


def test_changes_are_recorded_with_who_made_them(world):
    done = patch(world, category="billing", priority="high", status="in_progress")
    assert (done["category"], done["priority"], done["status"]) == (
        "billing",
        "high",
        "in_progress",
    )
    assert events(done) == ["category_changed", "priority_changed", "status_changed"]
    assert done["events"][1]["detail"] == {"from": "medium", "to": "high"}
    assert {e["actor"] for e in done["events"]} == {"agent"}
    assert len(patch(world, priority="high")["events"]) == 3  # no change, so nothing recorded


@pytest.mark.parametrize(
    "body", [{}, {"priority": None}, {"status": "escalated"}, {"resolved_by": "ai"}]
)
def test_update_refuses_bad_input(world, body):
    patch(world, expect=422, **body)


def test_resolve_and_reopen(world):
    done = patch(world, status="resolved")
    assert done["resolved_by"] == "human" and done["resolved_at"]
    escalate(world, expect=409)
    reply(world, expect=409)
    world.sql("UPDATE tickets SET csat_score = 5 WHERE subject = 'a'")
    again = patch(world, status="open")
    assert [again[k] for k in ("resolved_by", "resolved_at", "csat_score")] == [None] * 3
    assert events(again) == ["resolved", "reopened"]


def test_a_ticket_with_a_request_waiting_cannot_be_resolved(world):
    approval = world.pending()
    patch(world, status="resolved", expect=409)
    world.decide(approval, decision="reject")
    patch(world, status="resolved")


def test_escalate_needs_a_reason_and_happens_once(world):
    path = f"/{world.tickets[0].id}/escalate"
    call(world, "POST", path, expect=422, json={"reason": "   "})
    done = escalate(world)
    assert done["status"] == "escalated"
    assert done["events"][-1]["detail"] == {"reason": "wants a manager"}
    escalate(world, expect=409)


def test_reply_is_recorded_and_takes_over_from_ai(world):
    now = utcnow()
    with world.sessions() as db:
        ticket = db.get(Ticket, world.tickets[0].id)
        ticket.ai_involvement = "handled"
        chat = Conversation(customer_id=ticket.customer_id, ticket_id=ticket.id, handled_by="ai")
        chat.messages = [
            Message(sender="customer", body="Help", created_at=now - timedelta(minutes=2)),
            Message(sender="ai", body="Hello", created_at=now - timedelta(minutes=1)),
        ]
        db.add(chat)
        db.commit()
    done = reply(world)
    assert [(m["sender"], m["author"]) for m in done["messages"]] == [
        ("customer", "Test"),
        ("ai", "AI assistant"),
        ("agent", "agent"),
    ]
    assert (done["ai_involvement"], done["status"]) == ("assisted", "waiting_on_customer")
    first = done["first_response_at"]
    assert first is not None
    assert reply(world, body="More news")["first_response_at"] == first
    assert world.sql("SELECT handled_by FROM conversations") == [("human",)]

    # With no conversation yet, one is started. An escalated ticket stays escalated.
    escalate(world, 1)
    done = reply(world, 1)
    assert (len(done["messages"]), done["status"]) == (1, "escalated")


# --- Conversations -------------------------------------------------------------------------


def test_conversations_can_be_searched_and_read(world):
    reply(world, body="The refund rules are on page 9")
    url, headers = "/api/v1/conversations", world.auth("reviewer")

    def total(**params):
        return world.client.get(url, headers=headers, params=params).json()["total"]

    assert (total(), total(dataset="demo")) == (1, 0)
    assert (total(search="page 9"), total(search="page 10"), total(search="test")) == (1, 0, 1)
    assert (total(handled_by="human"), total(handled_by="ai")) == (1, 0)
    item = world.client.get(url, headers=headers).json()["items"][0]
    assert item["preview"] == "The refund rules are on page 9"
    assert item["ticket_reference"].startswith("TCK-")
    detail = world.client.get(f"{url}/{item['id']}", headers=headers).json()
    assert [m["author"] for m in detail["messages"]] == ["agent"]
    assert world.client.get(url).status_code == 401
    assert world.client.get(f"{url}/{world.tickets[0].id}", headers=headers).status_code == 404


# --- What the approvals page needs ---------------------------------------------------------


def test_approvals_say_who_what_and_whether_you_may_decide(world):
    small, large = world.pending(ticket=1, amount="50.00"), world.pending(amount="500.00")

    def seen_by(who, **params):
        r = world.client.get("/api/v1/approvals", headers=world.auth(who), params=params)
        assert r.status_code == 200, r.text
        return {a["id"]: a for a in r.json()}

    item = seen_by("reviewer")[small]
    assert item["customer_name"] == "Test" and item["ticket_subject"] == "b"
    assert (item["requested_by_name"], item["reviewer_name"]) == ("agent", None)
    assert item["cannot_decide"] is None
    assert seen_by("reviewer")[large]["cannot_decide"]  # above this reviewer's limit
    assert seen_by("manager")[large]["cannot_decide"] is None
    assert seen_by("agent")[small]["cannot_decide"]
    assert set(seen_by("manager", ticket_id=str(world.tickets[1].id))) == {small}
    assert set(seen_by("manager", dataset="live")) == {small, large}
    assert seen_by("manager", dataset="demo") == {}

    # The hint matches what the server then does.
    assert world.decide(large).status_code == 403
    assert world.decide(small).status_code == 200
    item = seen_by("reviewer")[small]
    assert item["reviewer_name"] == "reviewer" and "approved" in item["cannot_decide"]


def test_nobody_is_told_they_may_decide_their_own_request(world):
    own = world.pending(who="manager")
    r = world.client.get(f"/api/v1/approvals/{own}", headers=world.auth("manager"))
    assert r.json()["cannot_decide"]
    r = world.client.get(f"/api/v1/approvals/{own}", headers=world.auth("manager2"))
    assert r.json()["cannot_decide"] is None
