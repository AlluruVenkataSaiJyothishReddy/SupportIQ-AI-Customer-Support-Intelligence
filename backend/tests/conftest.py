"""Tests run on real PostgreSQL: SQLite cannot exercise the row locks and partial indexes that
prevent duplicate approvals. Each test gets its own database, cloned from a migrated template."""

import re
import uuid
import zlib
from dataclasses import dataclass, field
from decimal import Decimal

import pixeltable_pgserver
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

from alembic import command
from app.ai.index import KnowledgeIndex
from app.core.config import Settings
from app.core.permissions import RoleName
from app.core.security import hash_password
from app.integrations.base import Order
from app.integrations.demo import DemoAdapter
from app.main import create_app
from app.models import AuditLog, Customer, Role, Ticket, User
from app.security.gate import SecurityGate

PASSWORD = "correct horse battery"
PASSWORD_HASH = hash_password(PASSWORD)


def alembic_config(url) -> Config:
    config = Config("alembic.ini")
    config.attributes["url"] = url
    return config


@pytest.fixture(scope="session")
def pg(tmp_path_factory):
    server = pixeltable_pgserver.get_server(tmp_path_factory.mktemp("pg"))
    url = make_url(server.get_uri()).set(drivername="postgresql+psycopg")
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text("CREATE DATABASE template_app"))
    command.upgrade(alembic_config(url.set(database="template_app")), "head")
    yield admin, url
    admin.dispose()
    server.cleanup()


@pytest.fixture
def new_database(pg):
    """Factory for throwaway databases, migrated or empty."""
    admin, url = pg
    created = []

    def create(migrated=True):
        name = f"t_{uuid.uuid4().hex}"
        template = "template_app" if migrated else "template0"
        with admin.connect() as conn:
            conn.execute(text(f"CREATE DATABASE {name} TEMPLATE {template}"))
        created.append(name)
        return url.set(database=name)

    yield create
    with admin.connect() as conn:
        for name in created:
            conn.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))


@pytest.fixture
def settings(new_database, tmp_path):
    return Settings(
        _env_file=None,
        database_url=new_database().render_as_string(hide_password=False),
        jwt_secret="j" * 40,
        approval_signing_key="a" * 40,
        operations_mode="demo",
        llm_api_key=None,
        chroma_dir=tmp_path / "chroma",  # never the developer's own search index
    )


class RecordingAdapter(DemoAdapter):
    """The real demo adapter, plus a call log and an optional replacement behaviour."""

    def __init__(self):
        super().__init__(
            Order(reference, "customer@example.com", "processing", total, total, "USD", True)
            for reference, total in {"ORD-1001": Decimal(9999), "ORD-1002": Decimal(80)}.items()
        )
        self.calls = []
        self.behaviour = None

    def execute(self, action, arguments, idempotency_key):
        self.calls.append((action, arguments, idempotency_key))
        if self.behaviour:
            return self.behaviour()
        return super().execute(action, arguments, idempotency_key)


class StubClassifier:
    """Stands in for the AI provider. `answer` is a verdict, or an exception to raise."""

    def __init__(self, answer=False):
        self.answer = answer
        self.seen = []

    def is_injection(self, text):
        self.seen.append(text)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def embed(texts):
    """A stand-in for the embedding model: texts that share words are similar."""
    vectors = []
    for text_ in texts:
        vector = [0.0] * 256
        for word in re.findall(r"[a-z]{4,}", text_.lower()):
            vector[zlib.crc32(word[:5].encode()) % 256] += 1.0
        vector[0] += 0.01  # never all zero
        vectors.append(vector)
    return vectors


class StubModel:
    """Stands in for the chat model. Set `replies[Schema]` to an answer or an exception."""

    def __init__(self):
        self.replies = {}
        self.seen = []

    def ask(self, instructions, untrusted, answer):
        self.seen.append((answer.__name__, untrusted))
        reply = self.replies[answer.__name__]
        if callable(reply) and not isinstance(reply, Exception):
            reply = reply(untrusted)
        if isinstance(reply, Exception):
            raise reply
        return answer.model_validate(reply)


@dataclass
class World:
    client: TestClient
    adapter: RecordingAdapter
    settings: Settings
    sessions: object
    classifier: StubClassifier
    gate: SecurityGate
    model: StubModel
    index: KnowledgeIndex
    users: dict = field(default_factory=dict)
    tickets: list = field(default_factory=list)
    tokens: dict = field(default_factory=dict)

    def auth(self, who):
        if who not in self.tokens:
            r = self.client.post(
                "/api/v1/auth/login",
                json={"email": f"{who}@example.com", "password": PASSWORD},
            )
            assert r.status_code == 200, r.text
            self.tokens[who] = r.json()["access_token"]
        return {"Authorization": f"Bearer {self.tokens[who]}"}

    def request_action(self, who="agent", ticket=0, **request):
        body = {
            "action": "refund",
            "order_reference": self.tickets[ticket].order_reference,
            "reason": "charged twice",
            **request,
        }
        if body["action"] == "refund":
            body.setdefault("amount", "50.00")
        return self.client.post(
            "/api/v1/approvals",
            headers=self.auth(who),
            json={"ticket_id": str(self.tickets[ticket].id), "request": body},
        )

    def pending(self, **kwargs):
        r = self.request_action(**kwargs)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def decide(self, approval_id, who="reviewer", decision="approve", **extra):
        return self.client.post(
            f"/api/v1/approvals/{approval_id}/decision",
            headers=self.auth(who),
            json={"decision": decision, **extra},
        )

    def sql(self, statement, **params):
        with self.sessions() as db:
            result = db.execute(text(statement), params)
            rows = result.all() if result.returns_rows else None
            db.commit()
            return rows

    def audit(self, event):
        with self.sessions() as db:
            return list(
                db.scalars(select(AuditLog).where(AuditLog.event == event).order_by(AuditLog.id))
            )


@pytest.fixture
def world(settings, tmp_path):
    adapter = RecordingAdapter()
    classifier = StubClassifier()
    gate = SecurityGate(classifier)
    model = StubModel()
    index = KnowledgeIndex(tmp_path / "chroma", embed)
    app = create_app(settings, adapter, gate, model, index)
    sessions = app.state.session_factory
    with TestClient(app) as client, sessions() as db:
        w = World(client, adapter, settings, sessions, classifier, gate, model, index)
        people = {r.value: r for r in RoleName} | {
            "agent2": RoleName.AGENT,
            "manager2": RoleName.MANAGER,
        }
        for name, role in people.items():
            w.users[name] = User(
                email=f"{name}@example.com",
                full_name=name,
                password_hash=PASSWORD_HASH,
                roles=[db.get(Role, role.value)],
            )
        customer = Customer(name="Test", email="customer@example.com")
        w.tickets = [
            Ticket(customer=customer, subject="a", order_reference="ORD-1001"),
            Ticket(customer=customer, subject="b", order_reference="ORD-1002"),
            Ticket(customer=customer, subject="no order"),
        ]
        db.add_all([*w.users.values(), *w.tickets])
        db.commit()
        yield w
