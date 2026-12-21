"""permissions for working on tickets and reading reports

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

GRANTS = {
    "tickets.write": ("manager", "agent"),
    "tickets.assign": ("manager",),
    "reports.read": ("admin", "manager"),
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
