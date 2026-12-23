"""add oidc_id to user

Revision ID: d4f1a8c29e53
Revises: c7e3a9d14f20
Create Date: 2026-12-23 09:20:00.000000

"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision = "d4f1a8c29e53"
down_revision = "c7e3a9d14f20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column("oidc_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.create_index("ix_user_oidc_id", "user", ["oidc_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_user_oidc_id", table_name="user")
    op.drop_column("user", "oidc_id")
