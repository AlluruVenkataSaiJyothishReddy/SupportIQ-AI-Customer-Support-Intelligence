"""accounts that people ask for themselves

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

CHECK = "ck_users_waiting_is_not_active"


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("awaiting_approval", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.alter_column("users", "awaiting_approval", server_default=None)
    op.create_check_constraint(op.f(CHECK), "users", "NOT (awaiting_approval AND is_active)")


def downgrade() -> None:
    op.drop_constraint(op.f(CHECK), "users")
    op.drop_column("users", "awaiting_approval")
