import sys

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select

from alembic import command
from app import cli
from app.core.permissions import ROLE_PERMISSIONS
from app.main import create_app
from app.models import Role, User
from tests.conftest import alembic_config


def test_health(world):
    r = world.client.get("/health")
    assert r.json() == {
        "status": "ok",
        "database": "ok",
        "operations_mode": "demo",
        "ai_security": "configured",
    }
    assert r.headers["X-Request-ID"]


def test_health_reports_a_missing_database(settings):
    bad = settings.model_copy(
        update={"database_url": type(settings.database_url)("postgresql+psycopg://127.0.0.1:1/x")}
    )
    with TestClient(create_app(bad)) as client:
        assert client.get("/health").status_code == 503


def test_seeded_roles_match_the_code(world):
    with world.sessions() as db:
        seeded = {r.name: {p.name for p in r.permissions} for r in db.scalars(select(Role))}
    assert seeded == {r.value: {p.value for p in ps} for r, ps in ROLE_PERMISSIONS.items()}


def test_migrations_run_down_and_up_and_match_the_models(new_database):
    url = new_database(migrated=False)
    config = alembic_config(url)
    command.upgrade(config, "head")
    command.check(config)  # fails if the models have drifted from the migrations
    command.downgrade(config, "base")
    engine = create_engine(url)
    assert inspect(engine).get_table_names() == ["alembic_version"]
    engine.dispose()
    command.upgrade(config, "head")


def test_demo_seed_is_labelled_and_runs_once(settings, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(sys, "argv", ["cli", "seed-demo"])
    assert cli.main() == 0
    assert cli.main() == 1
    assert "already exists" in capsys.readouterr().err
    with create_app(settings).state.session_factory() as db:
        users = list(db.scalars(select(User)))
        assert len(users) == 4 and all(u.is_demo for u in users)
