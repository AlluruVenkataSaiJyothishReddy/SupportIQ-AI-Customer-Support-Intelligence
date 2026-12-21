"""security events and AI-proposed approvals

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SCAN_ROLES = ("admin", "manager", "agent")


def upgrade() -> None:
    op.create_table(
        "security_events",
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=60), nullable=False),
        sa.Column("rules", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("text_length", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("ticket_id", sa.Uuid(), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "state IN ('safe', 'blocked', 'unknown')", name=op.f("ck_security_events_state_valid")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name=op.f("fk_security_events_actor_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"], ["tickets.id"], name=op.f("fk_security_events_ticket_id_tickets")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_security_events")),
    )
    for column in ("state", "actor_id", "ticket_id"):
        op.create_index(op.f(f"ix_security_events_{column}"), "security_events", [column])
    op.execute(
        """
        CREATE FUNCTION security_events_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'security_events is append-only';
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER security_events_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON security_events
        FOR EACH STATEMENT EXECUTE FUNCTION security_events_append_only()
        """
    )

    op.add_column("approval_requests", sa.Column("security_event_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_approval_requests_security_event_id_security_events"),
        "approval_requests",
        "security_events",
        ["security_event_id"],
        ["id"],
    )
    # The signature now covers the new column, so older pending requests must be raised again.
    op.execute("UPDATE approval_requests SET status = 'expired' WHERE status = 'pending'")

    op.execute("INSERT INTO permissions (name) VALUES ('security.scan')")
    for role in SCAN_ROLES:
        op.execute(
            sa.text("INSERT INTO role_permissions VALUES (:role, 'security.scan')").bindparams(
                role=role
            )
        )


def downgrade() -> None:
    op.execute("DELETE FROM role_permissions WHERE permission_name = 'security.scan'")
    op.execute("DELETE FROM permissions WHERE name = 'security.scan'")
    op.execute("UPDATE approval_requests SET status = 'expired' WHERE status = 'pending'")
    op.drop_constraint(
        op.f("fk_approval_requests_security_event_id_security_events"), "approval_requests"
    )
    op.drop_column("approval_requests", "security_event_id")
    op.drop_table("security_events")
    op.execute("DROP FUNCTION security_events_append_only()")
