"""checks that read a version, and the check a software CVE row's version came from

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7b8c9d0e1f2"
down_revision: str | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "vuln_templates", sa.Column("reads_version", sa.Boolean(), nullable=True)
    )
    op.add_column(
        "software_cves",
        sa.Column("version_check", sa.String(length=200), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("software_cves", "version_check")
    op.drop_column("vuln_templates", "reads_version")
