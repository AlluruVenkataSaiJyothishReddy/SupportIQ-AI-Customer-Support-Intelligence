"""demo and live knowledge, and permissions for AI features

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

GRANTS = {
    "knowledge.read": ("admin", "manager", "reviewer", "agent"),
    "knowledge.manage": ("admin", "manager"),
    "ai.use": ("manager", "agent"),
}
TABLE = "knowledge_documents"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("is_demo", sa.Boolean(), nullable=False, server_default="false"))
    op.alter_column(TABLE, "is_demo", server_default=None)
    # Until now nothing was scanned, and "not scanned" is not "safe".
    op.add_column(
        TABLE,
        sa.Column("security_state", sa.String(20), nullable=False, server_default="unknown"),
    )
    op.alter_column(TABLE, "security_state", server_default=None)
    op.create_check_constraint(
        op.f("ck_knowledge_documents_security_state_valid"),
        TABLE,
        "security_state IN ('safe', 'blocked', 'unknown')",
    )
    op.create_check_constraint(
        op.f("ck_knowledge_documents_ready_is_not_blocked"),
        TABLE,
        "NOT (status = 'ready' AND security_state = 'blocked')",
    )
    op.drop_constraint("uq_knowledge_documents_sha256", TABLE)
    op.create_unique_constraint("uq_knowledge_documents_sha256", TABLE, ["sha256", "is_demo"])
    for permission, roles in GRANTS.items():
        op.execute(sa.text("INSERT INTO permissions (name) VALUES (:p)").bindparams(p=permission))
        for role in roles:
            op.execute(
                sa.text("INSERT INTO role_permissions VALUES (:r, :p)").bindparams(
                    r=role, p=permission
                )
            )


def downgrade() -> None:
    for permission in GRANTS:
        op.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_name = :p").bindparams(
                p=permission
            )
        )
        op.execute(sa.text("DELETE FROM permissions WHERE name = :p").bindparams(p=permission))
    op.drop_constraint("uq_knowledge_documents_sha256", TABLE)
    op.create_unique_constraint("uq_knowledge_documents_sha256", TABLE, ["sha256"])
    op.drop_constraint("ck_knowledge_documents_ready_is_not_blocked", TABLE)
    op.drop_constraint("ck_knowledge_documents_security_state_valid", TABLE)
    op.drop_column(TABLE, "security_state")
    op.drop_column(TABLE, "is_demo")
