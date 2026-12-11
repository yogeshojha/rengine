"""releases newer than the install, and the update check's switch and result

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e5f6a7b8c9d0"
down_revision: str | None = "d4e5f6a7b8c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "releases",
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("tag", sa.String(length=64), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("security", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("version"),
    )
    op.add_column(
        "instance_settings",
        sa.Column(
            "update_checks",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.add_column(
        "instance_settings",
        sa.Column("update_checked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "instance_settings",
        sa.Column("update_check_error", sa.String(length=300), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("instance_settings", "update_check_error")
    op.drop_column("instance_settings", "update_checked_at")
    op.drop_column("instance_settings", "update_checks")
    op.drop_table("releases")
