"""permissions for the dashboard

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

GRANTS = {
    "tickets.read": ("admin", "manager", "reviewer", "agent"),
    "analytics.read": ("admin", "manager", "reviewer", "agent"),
    "analytics.agents": ("admin", "manager"),
}


def upgrade() -> None:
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
