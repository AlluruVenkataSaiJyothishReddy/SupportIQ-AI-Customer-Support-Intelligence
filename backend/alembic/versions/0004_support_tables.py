"""support tables

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

# Existing tickets get these values; new ones get theirs from the application.
BACKFILL = {
    "description": "",
    "category": "other",
    "priority": "medium",
    "status": "open",
    "channel": "web",
    "ai_involvement": "none",
}
# Alembic does not detect check constraints on existing tables, so these are written by hand.
TICKET_CHECKS = {
    "category_valid": "category IN ('billing', 'technical', 'feature_request', 'account', 'other')",
    "priority_valid": "priority IN ('low', 'medium', 'high', 'urgent')",
    "status_valid": "status IN "
    "('open', 'in_progress', 'waiting_on_customer', 'escalated', 'resolved')",
    "sentiment_valid": "sentiment IN ('positive', 'neutral', 'negative')",
    "channel_valid": "channel IN ('web', 'email', 'chat', 'voice')",
    "ai_involvement_valid": "ai_involvement IN ('none', 'assisted', 'handled')",
    "resolved_by_valid": "resolved_by IN ('ai', 'human')",
    "resolution_complete": "(status = 'resolved') = (resolved_at IS NOT NULL) "
    "AND (resolved_at IS NULL) = (resolved_by IS NULL)",
    "ai_resolution_is_ai_handled": "resolved_by IS DISTINCT FROM 'ai' "
    "OR ai_involvement = 'handled'",
    "times_in_order": "first_response_at >= created_at AND resolved_at >= created_at",
    "csat_after_resolution": "csat_score IS NULL "
    "OR (csat_score BETWEEN 1 AND 5 AND resolved_at IS NOT NULL)",
}


def upgrade() -> None:
    op.add_column("customers", sa.Column("company", sa.String(length=200), nullable=True))
    op.create_unique_constraint("uq_customers_id_is_demo", "customers", ["id", "is_demo"])
    op.add_column(
        "tickets",
        sa.Column("number", sa.Integer(), sa.Identity(always=True, start=1001), nullable=False),
    )
    op.add_column(
        "tickets",
        sa.Column("description", sa.Text(), nullable=False, server_default=BACKFILL["description"]),
    )
    op.add_column(
        "tickets",
        sa.Column(
            "category", sa.String(length=40), nullable=False, server_default=BACKFILL["category"]
        ),
    )
    op.add_column(
        "tickets",
        sa.Column(
            "priority", sa.String(length=20), nullable=False, server_default=BACKFILL["priority"]
        ),
    )
    op.add_column(
        "tickets",
        sa.Column(
            "status", sa.String(length=30), nullable=False, server_default=BACKFILL["status"]
        ),
    )
    op.add_column("tickets", sa.Column("sentiment", sa.String(length=20), nullable=True))
    op.add_column(
        "tickets",
        sa.Column(
            "channel", sa.String(length=20), nullable=False, server_default=BACKFILL["channel"]
        ),
    )
    op.add_column(
        "tickets",
        sa.Column(
            "ai_involvement",
            sa.String(length=20),
            nullable=False,
            server_default=BACKFILL["ai_involvement"],
        ),
    )
    op.add_column("tickets", sa.Column("assignee_id", sa.Uuid(), nullable=True))
    op.add_column(
        "tickets", sa.Column("first_response_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("tickets", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tickets", sa.Column("resolved_by", sa.String(length=20), nullable=True))
    op.add_column("tickets", sa.Column("csat_score", sa.Integer(), nullable=True))
    op.add_column(
        "tickets",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(op.f("ix_tickets_assignee_id"), "tickets", ["assignee_id"], unique=False)
    op.create_index("ix_tickets_created_at", "tickets", ["created_at"], unique=False)
    op.create_index(op.f("ix_tickets_resolved_at"), "tickets", ["resolved_at"], unique=False)
    op.create_index(
        "ix_tickets_status_priority_created_at",
        "tickets",
        ["status", "priority", "created_at"],
        unique=False,
    )
    op.create_unique_constraint("uq_tickets_id_customer_id", "tickets", ["id", "customer_id"])
    op.create_unique_constraint(op.f("uq_tickets_number"), "tickets", ["number"])
    op.drop_constraint(op.f("fk_tickets_customer_id_customers"), "tickets", type_="foreignkey")
    op.create_foreign_key(
        "fk_tickets_customer_id_is_demo_customers",
        "tickets",
        "customers",
        ["customer_id", "is_demo"],
        ["id", "is_demo"],
        onupdate="CASCADE",
    )
    op.create_foreign_key(
        op.f("fk_tickets_assignee_id_users"), "tickets", "users", ["assignee_id"], ["id"]
    )
    op.create_table(
        "ai_evaluations",
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("status_reason", sa.String(length=300), nullable=True),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("dataset", sa.String(length=200), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column(
            "scores", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "CASE WHEN status = 'completed' THEN scores IS NOT NULL AND sample_count > 0 "
            "ELSE scores IS NULL AND status_reason IS NOT NULL END",
            name=op.f("ck_ai_evaluations_scores_only_when_completed"),
        ),
        sa.CheckConstraint(
            "kind IN ('classification', 'retrieval', 'answer_quality', 'injection_detection')",
            name=op.f("ck_ai_evaluations_kind_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'failed', 'not_run')",
            name=op.f("ck_ai_evaluations_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_evaluations")),
    )
    op.create_index(op.f("ix_ai_evaluations_kind"), "ai_evaluations", ["kind"], unique=False)
    op.create_table(
        "knowledge_documents",
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("status_reason", sa.String(length=300), nullable=True),
        sa.Column("uploaded_by_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('processing', 'ready', 'failed', 'blocked')",
            name=op.f("ck_knowledge_documents_status_valid"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('failed', 'blocked') OR status_reason IS NOT NULL",
            name=op.f("ck_knowledge_documents_problem_has_reason"),
        ),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_knowledge_documents_size_positive")),
        sa.ForeignKeyConstraint(
            ["uploaded_by_id"],
            ["users.id"],
            name=op.f("fk_knowledge_documents_uploaded_by_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_documents")),
        sa.UniqueConstraint("sha256", name=op.f("uq_knowledge_documents_sha256")),
    )
    op.create_index(
        op.f("ix_knowledge_documents_status"), "knowledge_documents", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_knowledge_documents_uploaded_by_id"),
        "knowledge_documents",
        ["uploaded_by_id"],
        unique=False,
    )
    op.create_table(
        "conversations",
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("handled_by", sa.String(length=20), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "channel IN ('web', 'email', 'chat', 'voice')",
            name=op.f("ck_conversations_channel_valid"),
        ),
        sa.CheckConstraint(
            "handled_by IN ('ai', 'human')", name=op.f("ck_conversations_handled_by_valid")
        ),
        sa.ForeignKeyConstraint(
            ["customer_id", "is_demo"],
            ["customers.id", "customers.is_demo"],
            name="fk_conversations_customer_id_is_demo_customers",
            onupdate="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id", "customer_id"],
            ["tickets.id", "tickets.customer_id"],
            name="fk_conversations_ticket_id_customer_id_tickets",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
    )
    op.create_index("ix_conversations_created_at", "conversations", ["created_at"], unique=False)
    op.create_index(
        op.f("ix_conversations_customer_id"), "conversations", ["customer_id"], unique=False
    )
    op.create_index(
        op.f("ix_conversations_ticket_id"), "conversations", ["ticket_id"], unique=False
    )
    op.create_table(
        "document_chunks",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("heading", sa.String(length=500), nullable=True),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["knowledge_documents.id"],
            name=op.f("fk_document_chunks_document_id_knowledge_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_chunks")),
        sa.UniqueConstraint("document_id", "position", name="uq_document_chunks_document_position"),
    )
    op.create_table(
        "ticket_events",
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("actor_kind", sa.String(length=20), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("event", sa.String(length=60), nullable=False),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "(actor_kind = 'user') = (actor_id IS NOT NULL)",
            name=op.f("ck_ticket_events_actor_complete"),
        ),
        sa.CheckConstraint(
            "actor_kind IN ('user', 'ai', 'system')", name=op.f("ck_ticket_events_actor_kind_valid")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name=op.f("fk_ticket_events_actor_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"], ["tickets.id"], name=op.f("fk_ticket_events_ticket_id_tickets")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ticket_events")),
    )
    op.create_index(
        "ix_ticket_events_ticket_id_occurred_at",
        "ticket_events",
        ["ticket_id", "occurred_at"],
        unique=False,
    )
    op.create_table(
        "messages",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("sender", sa.String(length=20), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("intent", sa.String(length=60), nullable=True),
        sa.Column("sentiment", sa.String(length=20), nullable=True),
        sa.Column("citations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("security_event_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(sender = 'agent') = (author_id IS NOT NULL)", name=op.f("ck_messages_author_complete")
        ),
        sa.CheckConstraint(
            "sender IN ('customer', 'ai', 'agent')", name=op.f("ck_messages_sender_valid")
        ),
        sa.CheckConstraint(
            "sentiment IN ('positive', 'neutral', 'negative')",
            name=op.f("ck_messages_sentiment_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], name=op.f("fk_messages_author_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_messages_conversation_id_conversations"),
        ),
        sa.ForeignKeyConstraint(
            ["security_event_id"],
            ["security_events.id"],
            name=op.f("fk_messages_security_event_id_security_events"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_messages")),
    )
    op.create_index(
        "ix_messages_conversation_id_created_at",
        "messages",
        ["conversation_id", "created_at"],
        unique=False,
    )
    for column in BACKFILL:
        op.alter_column("tickets", column, server_default=None)
    for name, rule in TICKET_CHECKS.items():
        op.create_check_constraint(op.f(f"ck_tickets_{name}"), "tickets", rule)
    op.execute(
        """
        CREATE FUNCTION ticket_events_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'ticket_events is append-only';
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER ticket_events_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON ticket_events
        FOR EACH STATEMENT EXECUTE FUNCTION ticket_events_append_only()
        """
    )


def downgrade() -> None:
    op.drop_index("ix_messages_conversation_id_created_at", table_name="messages")
    op.drop_table("messages")
    op.drop_index("ix_ticket_events_ticket_id_occurred_at", table_name="ticket_events")
    op.drop_table("ticket_events")
    op.drop_table("document_chunks")
    op.drop_index(op.f("ix_conversations_ticket_id"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_customer_id"), table_name="conversations")
    op.drop_index("ix_conversations_created_at", table_name="conversations")
    op.drop_table("conversations")
    op.drop_index(op.f("ix_knowledge_documents_uploaded_by_id"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_status"), table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
    op.drop_index(op.f("ix_ai_evaluations_kind"), table_name="ai_evaluations")
    op.drop_table("ai_evaluations")
    for name in TICKET_CHECKS:
        op.drop_constraint(op.f(f"ck_tickets_{name}"), "tickets", type_="check")
    op.drop_constraint(op.f("fk_tickets_assignee_id_users"), "tickets", type_="foreignkey")
    op.drop_constraint("fk_tickets_customer_id_is_demo_customers", "tickets", type_="foreignkey")
    op.create_foreign_key(
        op.f("fk_tickets_customer_id_customers"), "tickets", "customers", ["customer_id"], ["id"]
    )
    op.drop_constraint(op.f("uq_tickets_number"), "tickets", type_="unique")
    op.drop_constraint("uq_tickets_id_customer_id", "tickets", type_="unique")
    op.drop_index("ix_tickets_status_priority_created_at", table_name="tickets")
    op.drop_index(op.f("ix_tickets_resolved_at"), table_name="tickets")
    op.drop_index("ix_tickets_created_at", table_name="tickets")
    op.drop_index(op.f("ix_tickets_assignee_id"), table_name="tickets")
    op.drop_column("tickets", "updated_at")
    op.drop_column("tickets", "csat_score")
    op.drop_column("tickets", "resolved_by")
    op.drop_column("tickets", "resolved_at")
    op.drop_column("tickets", "first_response_at")
    op.drop_column("tickets", "assignee_id")
    op.drop_column("tickets", "ai_involvement")
    op.drop_column("tickets", "channel")
    op.drop_column("tickets", "sentiment")
    op.drop_column("tickets", "status")
    op.drop_column("tickets", "priority")
    op.drop_column("tickets", "category")
    op.drop_column("tickets", "description")
    op.drop_column("tickets", "number")
    op.drop_constraint("uq_customers_id_is_demo", "customers", type_="unique")
    op.drop_column("customers", "company")
    op.execute("DROP FUNCTION ticket_events_append_only()")
