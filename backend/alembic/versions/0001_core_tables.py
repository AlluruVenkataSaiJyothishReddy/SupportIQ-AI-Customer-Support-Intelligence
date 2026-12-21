"""core tables

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Copied here on purpose: a migration must not change when the application code does.
ROLE_PERMISSIONS = {
    "admin": ["approvals.read_all", "audit.read", "users.manage"],
    "manager": [
        "approvals.request",
        "approvals.read_own",
        "approvals.read_all",
        "approvals.decide.cancel_order",
        "approvals.decide.refund",
        "approvals.decide.refund_unlimited",
        "audit.read",
    ],
    "reviewer": [
        "approvals.read_own",
        "approvals.read_all",
        "approvals.decide.cancel_order",
        "approvals.decide.refund",
    ],
    "agent": ["approvals.request", "approvals.read_own"],
}


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
        sa.UniqueConstraint("email", name=op.f("uq_customers_email")),
    )
    op.create_table(
        "permissions",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_permissions")),
    )
    op.create_table(
        "roles",
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_roles")),
    )
    op.create_table(
        "users",
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("token_version", sa.Integer(), nullable=False),
        sa.Column("failed_logins", sa.Integer(), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("event", sa.String(length=80), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("target_type", sa.String(length=40), nullable=True),
        sa.Column("target_id", sa.String(length=80), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name=op.f("fk_audit_logs_actor_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(op.f("ix_audit_logs_actor_id"), "audit_logs", ["actor_id"], unique=False)
    op.create_index(op.f("ix_audit_logs_event"), "audit_logs", ["event"], unique=False)
    op.create_index(op.f("ix_audit_logs_occurred_at"), "audit_logs", ["occurred_at"], unique=False)
    op.create_table(
        "role_permissions",
        sa.Column("role_name", sa.String(length=40), nullable=False),
        sa.Column("permission_name", sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission_name"],
            ["permissions.name"],
            name=op.f("fk_role_permissions_permission_name_permissions"),
        ),
        sa.ForeignKeyConstraint(
            ["role_name"],
            ["roles.name"],
            name=op.f("fk_role_permissions_role_name_roles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("role_name", "permission_name", name=op.f("pk_role_permissions")),
    )
    op.create_table(
        "tickets",
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=False),
        sa.Column("order_reference", sa.String(length=40), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customers.id"], name=op.f("fk_tickets_customer_id_customers")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tickets")),
    )
    op.create_index(op.f("ix_tickets_customer_id"), "tickets", ["customer_id"], unique=False)
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_name", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_name"], ["roles.name"], name=op.f("fk_user_roles_role_name_roles")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_roles_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "role_name", name=op.f("pk_user_roles")),
    )
    op.create_table(
        "approval_requests",
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("order_reference", sa.String(length=40), nullable=False),
        sa.Column("arguments", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("signature", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_by_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('refund', 'cancel_order')", name=op.f("ck_approval_requests_action_valid")
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired')",
            name=op.f("ck_approval_requests_status_valid"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('approved', 'rejected') "
            "OR (reviewer_id IS NOT NULL AND decided_at IS NOT NULL)",
            name=op.f("ck_approval_requests_decision_has_reviewer"),
        ),
        sa.CheckConstraint(
            "reviewer_id IS NULL OR reviewer_id <> requested_by_id",
            name=op.f("ck_approval_requests_no_self_review"),
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_id"],
            ["users.id"],
            name=op.f("fk_approval_requests_requested_by_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"], ["users.id"], name=op.f("fk_approval_requests_reviewer_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"], ["tickets.id"], name=op.f("fk_approval_requests_ticket_id_tickets")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approval_requests")),
    )
    op.create_index(
        op.f("ix_approval_requests_requested_by_id"),
        "approval_requests",
        ["requested_by_id"],
        unique=False,
    )
    op.create_index(
        "ix_approval_requests_status_expires_at",
        "approval_requests",
        ["status", "expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_approval_requests_ticket_id"), "approval_requests", ["ticket_id"], unique=False
    )
    op.create_index(
        "uq_approval_requests_open",
        "approval_requests",
        ["action", "order_reference"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "business_operations",
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("order_reference", sa.String(length=40), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("provider_reference", sa.String(length=200), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('refund', 'cancel_order')", name=op.f("ck_business_operations_action_valid")
        ),
        sa.CheckConstraint(
            "mode IN ('demo', 'sandbox', 'production')",
            name=op.f("ck_business_operations_mode_valid"),
        ),
        sa.CheckConstraint(
            "status <> 'confirmed' OR mode <> 'demo'",
            name=op.f("ck_business_operations_demo_never_confirmed"),
        ),
        sa.CheckConstraint(
            "status <> 'simulated' OR mode = 'demo'",
            name=op.f("ck_business_operations_simulated_only_in_demo"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'simulated', 'confirmed', 'failed', 'unknown')",
            name=op.f("ck_business_operations_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["approval_id"],
            ["approval_requests.id"],
            name=op.f("fk_business_operations_approval_id_approval_requests"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_operations")),
        sa.UniqueConstraint("approval_id", name=op.f("uq_business_operations_approval_id")),
    )
    op.create_index(
        "uq_business_operations_live",
        "business_operations",
        ["action", "order_reference"],
        unique=True,
        postgresql_where=sa.text("status <> 'failed'"),
    )

    _seed_roles()
    op.execute(
        """
        CREATE FUNCTION audit_logs_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only';
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_logs_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_logs
        FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_append_only()
        """
    )


def _seed_roles() -> None:
    permissions = sorted({p for granted in ROLE_PERMISSIONS.values() for p in granted})
    op.bulk_insert(
        sa.table("permissions", sa.column("name", sa.String)), [{"name": p} for p in permissions]
    )
    op.bulk_insert(
        sa.table("roles", sa.column("name", sa.String)), [{"name": r} for r in ROLE_PERMISSIONS]
    )
    op.bulk_insert(
        sa.table(
            "role_permissions",
            sa.column("role_name", sa.String),
            sa.column("permission_name", sa.String),
        ),
        [
            {"role_name": role, "permission_name": permission}
            for role, granted in ROLE_PERMISSIONS.items()
            for permission in granted
        ],
    )


def downgrade() -> None:
    op.drop_index(
        "uq_business_operations_live",
        table_name="business_operations",
        postgresql_where=sa.text("status <> 'failed'"),
    )
    op.drop_table("business_operations")
    op.drop_index(
        "uq_approval_requests_open",
        table_name="approval_requests",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.drop_index(op.f("ix_approval_requests_ticket_id"), table_name="approval_requests")
    op.drop_index("ix_approval_requests_status_expires_at", table_name="approval_requests")
    op.drop_index(op.f("ix_approval_requests_requested_by_id"), table_name="approval_requests")
    op.drop_table("approval_requests")
    op.drop_table("user_roles")
    op.drop_index(op.f("ix_tickets_customer_id"), table_name="tickets")
    op.drop_table("tickets")
    op.drop_table("role_permissions")
    op.drop_index(op.f("ix_audit_logs_occurred_at"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_event"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_actor_id"), table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_table("users")
    op.drop_table("roles")
    op.drop_table("permissions")
    op.drop_table("customers")
    op.execute("DROP FUNCTION audit_logs_append_only()")
