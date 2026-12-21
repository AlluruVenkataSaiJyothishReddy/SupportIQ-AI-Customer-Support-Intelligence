from datetime import timedelta

import pytest
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from alembic import command
from app.core.db import build_engine, build_session_factory
from app.core.security import utcnow
from app.models import (
    AIEvaluation,
    Base,
    Conversation,
    Customer,
    DocumentChunk,
    KnowledgeDocument,
    Message,
    Ticket,
    TicketEvent,
    User,
)
from app.services import demo_data
from tests.conftest import alembic_config


def test_every_check_constraint_in_the_models_exists_in_the_database(world):
    """`alembic check` ignores check constraints, so compare them here."""
    with world.sessions() as db:
        inspector = inspect(db.connection())
        for table in Base.metadata.sorted_tables:
            actual = {c["name"] for c in inspector.get_check_constraints(table.name)}
            expected = {
                str(c.name)
                for c in table.constraints
                if c.__visit_name__ in ("check_constraint", "table_or_column_check_constraint")
            }
            assert actual == expected, table.name


def test_existing_tickets_survive_the_upgrade(new_database):
    url = new_database(migrated=False)
    command.upgrade(alembic_config(url), "0003")
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO customers (id, name, email, is_demo) "
                "VALUES (gen_random_uuid(), 'A', 'a@example.com', false)"
            )
        )
        c.execute(
            text(
                "INSERT INTO tickets (id, customer_id, subject, is_demo) "
                "SELECT gen_random_uuid(), id, 'old', false FROM customers"
            )
        )
    command.upgrade(alembic_config(url), "head")
    with engine.connect() as c:
        row = c.execute(text("SELECT number, status, category, sentiment FROM tickets")).one()
    engine.dispose()
    assert tuple(row) == (1001, "open", "other", None)


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ("status = 'resolved'", "resolution_complete"),
        ("status = 'done'", "status_valid"),
        ("priority = 'whenever'", "priority_valid"),
        ("csat_score = 5", "csat_after_resolution"),
        ("first_response_at = created_at - interval '1 minute'", "times_in_order"),
        (
            "status = 'resolved', resolved_at = now(), resolved_by = 'ai'",
            "ai_resolution_is_ai_handled",
        ),
        (
            "status = 'resolved', resolved_at = now(), resolved_by = 'human', csat_score = 6",
            "csat_after_resolution",
        ),
        ("is_demo = true", "is_demo_customers"),
    ],
)
def test_contradictory_tickets_are_refused(world, change, constraint):
    with pytest.raises(IntegrityError, match=constraint):
        world.sql(f"UPDATE tickets SET {change}")


def test_a_conversation_cannot_use_another_customers_ticket(world):
    with world.sessions() as db:
        other = Customer(name="Other", email="other@example.com")
        db.add(other)
        db.flush()
        db.add(Conversation(customer=other, ticket_id=world.tickets[0].id, handled_by="human"))
        with pytest.raises(IntegrityError, match="ticket_id_customer_id"):
            db.flush()


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "not_run", "status_reason": "no API key", "scores": {"accuracy": 1.0}},
        {"status": "failed", "scores": None},  # no reason given
        {"status": "completed", "scores": None, "sample_count": 5},
        {"status": "completed", "scores": {"accuracy": 1.0}, "sample_count": 0},
    ],
)
def test_evaluations_cannot_claim_scores_they_did_not_measure(world, fields):
    with world.sessions() as db:
        db.add(AIEvaluation(kind="classification", model="m", dataset="d", **fields))
        with pytest.raises(IntegrityError, match="scores_only_when_completed"):
            db.flush()


def test_deleting_a_document_deletes_its_chunks_and_files_are_unique(world):
    def document():
        return KnowledgeDocument(
            title="Refunds",
            filename="r.md",
            content_type="text/markdown",
            size_bytes=10,
            sha256="0" * 64,
            uploaded_by_id=world.users["manager"].id,
            chunks=[DocumentChunk(position=0, content="text")],
        )

    with world.sessions() as db:
        first = document()
        db.add(first)
        db.commit()
        db.add(document())
        with pytest.raises(IntegrityError, match="sha256"):
            db.flush()
        db.rollback()
        db.delete(first)
        db.commit()
        assert db.scalar(select(func.count()).select_from(DocumentChunk)) == 0


# --- Demo data ----------------------------------------------------------------------------


@pytest.fixture
def demo(settings):
    engine = build_engine(settings.database_url.get_secret_value())
    with build_session_factory(engine)() as db:
        demo_data.create_users(db)
        demo_data.create_order_tickets(db)
        demo_data.create_history(db)
        yield db
    engine.dispose()


def test_demo_data_is_all_labelled_and_plausible(demo):
    now = utcnow()
    tickets = list(demo.scalars(select(Ticket).order_by(Ticket.number)))
    assert len(tickets) > 400
    assert all(t.is_demo for t in tickets)
    for model in (Customer, User):
        rows = list(demo.scalars(select(model)))
        assert all(r.is_demo and r.email.endswith("example.com") for r in rows)

    history = [t for t in tickets if t.order_reference is None]
    assert [t.created_at for t in history] == sorted(t.created_at for t in history)
    assert all(
        moment <= now
        for t in history
        for moment in (t.created_at, t.first_response_at, t.resolved_at)
        if moment
    )
    assert min(t.created_at for t in history) > now - timedelta(days=181)
    # Enough variety for every chart on the dashboard.
    for column in ("category", "priority", "status", "sentiment", "channel", "ai_involvement"):
        assert len({getattr(t, column) for t in history}) >= 3, column
    assert {t.resolved_by for t in history} == {"ai", "human", None}
    assert len({t.assignee_id for t in history}) == 5  # four agents, plus unassigned


def test_demo_conversations_and_events_match_their_tickets(demo):
    def count(query):
        return demo.scalar(select(func.count()).select_from(query.subquery()))

    unanswered = count(
        select(Ticket.id).where(
            Ticket.first_response_at.is_(None), Ticket.order_reference.is_(None)
        )
    )
    total = count(select(Conversation.id))
    assert count(select(Message.id)) == 2 * total - unanswered
    resolved_events = count(select(TicketEvent.id).where(TicketEvent.event == "resolved"))
    assert resolved_events == count(select(Ticket.id).where(Ticket.resolved_at.is_not(None)))
    assert count(select(AIEvaluation.id)) == 0  # measured results are never invented


def test_demo_data_is_added_once_and_history_is_append_only(demo):
    assert demo_data.create_users(demo) == []
    assert demo_data.create_order_tickets(demo) == []
    assert demo_data.create_history(demo) == 0
    with pytest.raises(DBAPIError, match="append-only"):
        demo.execute(text("DELETE FROM ticket_events"))
