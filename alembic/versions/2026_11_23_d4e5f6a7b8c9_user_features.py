"""users hold features, targets record who follows new checks

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-11-23
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "d4e5f6a7b8c9"
down_revision: str | None = "c3d4e5f6a7b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# DEFAULT_FEATURES at this release
GRANTED: list[str] = [
    "scans",
    "scan_setup",
    "tripwires",
    "targets",
    "triage",
    "delete",
    "secrets",
    "reporting",
    "issues",
    "burp",
    "toolbox",
    "api_access",
]

# the latest completed census run's creator
NEW_CHECKS_BY = """
UPDATE targets t
SET new_checks_by = latest.created_by
FROM (
    SELECT DISTINCT ON (s.target_id) s.target_id, s.created_by
    FROM scans s
    WHERE s.status = 'completed'
      AND s.scope = 'full'
      AND EXISTS (SELECT 1 FROM scan_activities a WHERE a.scan_id = s.id)
    ORDER BY s.target_id, coalesce(s.started_at, s.created_at) DESC
) latest
WHERE latest.target_id = t.id AND t.new_checks
"""


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "features",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.execute(
        sa.text("UPDATE users SET features = CAST(:granted AS jsonb)").bindparams(
            granted=json.dumps(GRANTED)
        )
    )
    op.add_column("targets", sa.Column("new_checks_by", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "targets_new_checks_by_fkey",
        "targets",
        "users",
        ["new_checks_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.execute(NEW_CHECKS_BY)
    op.add_column(
        "exports",
        sa.Column("masked", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("exports", "masked")
    op.drop_constraint("targets_new_checks_by_fkey", "targets", type_="foreignkey")
    op.drop_column("targets", "new_checks_by")
    op.drop_column("users", "features")
