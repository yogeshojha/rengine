"""mobile apps declared by a target's hosts

Revision ID: c1d2e3f4a5b6
Revises: a7b8c9d0e1f2
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c1d2e3f4a5b6"
down_revision: str | None = "a7b8c9d0e1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "targets",
        sa.Column(
            "mobile_apps_status",
            postgresql.ENUM(name="taskstatus", create_type=False),
            server_default="SKIPPED",
            nullable=False,
        ),
    )
    op.alter_column("targets", "mobile_apps_status", server_default=None)
    op.add_column(
        "targets",
        sa.Column("mobile_apps_error", sa.VARCHAR(length=1000), nullable=True),
    )
    op.create_index("ix_targets_mobile_apps_status", "targets", ["mobile_apps_status"])

    op.add_column(
        "instance_settings",
        sa.Column(
            "mobile_app_lookups",
            sa.BOOLEAN(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )

    op.create_table(
        "target_mobile_apps",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("target_id", sa.UUID(), nullable=False),
        sa.Column(
            "first_checked_at", postgresql.TIMESTAMP(timezone=True), nullable=False
        ),
        sa.Column("checked_at", postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("hosts", sa.JSON(), nullable=False),
        sa.Column("hosts_failed", sa.INTEGER(), nullable=False),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name="target_mobile_apps_target_id_fkey",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="target_mobile_apps_pkey"),
    )
    op.create_index(
        "ix_target_mobile_apps_target_id",
        "target_mobile_apps",
        ["target_id"],
        unique=True,
    )

    op.create_table(
        "mobile_apps",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("target_id", sa.UUID(), nullable=False),
        sa.Column("platform", sa.VARCHAR(length=16), nullable=False),
        sa.Column("identifier", sa.VARCHAR(length=300), nullable=False),
        sa.Column("app_id", sa.VARCHAR(length=255), nullable=False),
        sa.Column("team_id", sa.VARCHAR(length=32), nullable=True),
        sa.Column("build", sa.VARCHAR(length=16), nullable=False),
        sa.Column("fingerprints", sa.INTEGER(), nullable=False),
        sa.Column("hosts", sa.JSON(), nullable=False),
        sa.Column("grants", sa.JSON(), nullable=False),
        sa.Column("name", sa.VARCHAR(length=255), nullable=True),
        sa.Column("seller", sa.VARCHAR(length=255), nullable=True),
        sa.Column("store_url", sa.VARCHAR(length=500), nullable=True),
        sa.Column(
            "store_checked_at", postgresql.TIMESTAMP(timezone=True), nullable=True
        ),
        sa.Column("first_seen", postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("last_seen", postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name="mobile_apps_target_id_fkey",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="mobile_apps_pkey"),
        sa.UniqueConstraint(
            "target_id", "platform", "identifier", name="uq_mobile_apps_identity"
        ),
    )
    op.create_index(
        "ix_mobile_apps_target_first_seen", "mobile_apps", ["target_id", "first_seen"]
    )

    op.create_table(
        "mobile_app_changes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("target_id", sa.UUID(), nullable=False),
        sa.Column("scan_id", sa.UUID(), nullable=True),
        sa.Column("checked_at", postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column(
            "previous_checked_at", postgresql.TIMESTAMP(timezone=True), nullable=True
        ),
        sa.Column("apps_from", sa.INTEGER(), nullable=False),
        sa.Column("apps_to", sa.INTEGER(), nullable=False),
        sa.Column("added", sa.JSON(), nullable=False),
        sa.Column("removed", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name="mobile_app_changes_target_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scans.id"],
            name="mobile_app_changes_scan_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="mobile_app_changes_pkey"),
    )
    op.create_index(
        "ix_mobile_app_changes_target_checked",
        "mobile_app_changes",
        ["target_id", "checked_at"],
    )
    op.create_index("ix_mobile_app_changes_scan_id", "mobile_app_changes", ["scan_id"])


def downgrade() -> None:
    op.drop_index("ix_mobile_app_changes_scan_id", table_name="mobile_app_changes")
    op.drop_index(
        "ix_mobile_app_changes_target_checked", table_name="mobile_app_changes"
    )
    op.drop_table("mobile_app_changes")
    op.drop_index("ix_mobile_apps_target_first_seen", table_name="mobile_apps")
    op.drop_table("mobile_apps")
    op.drop_index("ix_target_mobile_apps_target_id", table_name="target_mobile_apps")
    op.drop_table("target_mobile_apps")
    op.drop_column("instance_settings", "mobile_app_lookups")
    op.drop_index("ix_targets_mobile_apps_status", table_name="targets")
    op.drop_column("targets", "mobile_apps_error")
    op.drop_column("targets", "mobile_apps_status")
