"""bind approvals to an operations mode and allow unclear operations to be resolved

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

GRANTS = [
    ("orders.read", ("manager", "reviewer", "agent")),
    ("operations.resolve", ("manager",)),
]
INDEXES = [
    ("uq_approval_requests_open", "approval_requests", "status = 'pending'"),
    ("uq_business_operations_live", "business_operations", "status <> 'failed'"),
]


def _rebuild_indexes(columns: list[str]) -> None:
    for name, table, where in INDEXES:
        op.drop_index(name, table_name=table)
        op.create_index(name, table, columns, unique=True, postgresql_where=sa.text(where))


def upgrade() -> None:
    # Only demo mode existed before this migration.
    op.add_column(
        "approval_requests",
        sa.Column("mode", sa.String(length=20), nullable=False, server_default="demo"),
    )
    op.alter_column("approval_requests", "mode", server_default=None)
    op.create_check_constraint(
        op.f("ck_approval_requests_mode_valid"),
        "approval_requests",
        "mode IN ('demo', 'sandbox', 'production')",
    )
    # The signature now covers the mode, so older pending requests must be raised again.
    op.execute("UPDATE approval_requests SET status = 'expired' WHERE status = 'pending'")
    _rebuild_indexes(["mode", "action", "order_reference"])

    op.add_column("business_operations", sa.Column("resolved_by_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_business_operations_resolved_by_id_users"),
        "business_operations",
        "users",
        ["resolved_by_id"],
        ["id"],
    )
    for permission, roles in GRANTS:
        op.execute(sa.text("INSERT INTO permissions (name) VALUES (:p)").bindparams(p=permission))
        for role in roles:
            op.execute(
                sa.text("INSERT INTO role_permissions VALUES (:r, :p)").bindparams(
                    r=role, p=permission
                )
            )


def downgrade() -> None:
    for permission, _ in GRANTS:
        for table, column in (("role_permissions", "permission_name"), ("permissions", "name")):
            op.execute(
                sa.text(f"DELETE FROM {table} WHERE {column} = :p").bindparams(p=permission)  # noqa: S608
            )
    op.drop_constraint(op.f("fk_business_operations_resolved_by_id_users"), "business_operations")
    op.drop_column("business_operations", "resolved_by_id")
    op.execute("UPDATE approval_requests SET status = 'expired' WHERE status = 'pending'")
    _rebuild_indexes(["action", "order_reference"])
    op.drop_constraint(op.f("ck_approval_requests_mode_valid"), "approval_requests")
    op.drop_column("approval_requests", "mode")
