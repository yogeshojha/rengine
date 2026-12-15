"""affected versions from the CVE record, and which source a software CVE row read

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f6a7b8c9d0e1"
down_revision: str | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cve_records",
        sa.Column("cve", sa.String(length=30), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=True),
        sa.Column("cvss_score", sa.Float(), nullable=True),
        sa.Column("cvss_vector", sa.String(length=200), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("cve", name="cve_records_pkey"),
    )
    op.create_table(
        "cve_record_ranges",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("cve", sa.String(length=30), nullable=False),
        sa.Column("vendor", sa.String(length=200), nullable=False),
        sa.Column("product", sa.String(length=200), nullable=False),
        sa.Column("version_kind", sa.String(length=1), nullable=False),
        sa.Column("exact_key", sa.String(length=160), nullable=True),
        sa.Column("start_key", sa.String(length=160), nullable=True),
        sa.Column(
            "start_incl", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("end_key", sa.String(length=160), nullable=True),
        sa.Column(
            "end_incl", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "conditional", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="cve_record_ranges_pkey"),
    )
    op.create_index("ix_cve_record_ranges_cve", "cve_record_ranges", ["cve"])
    op.create_index(
        "ix_cve_record_ranges_lookup",
        "cve_record_ranges",
        ["product", "version_kind", "vendor"],
    )
    op.add_column(
        "software_cves",
        sa.Column(
            "range_source",
            sa.String(length=16),
            server_default="nvd",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("software_cves", "range_source")
    op.drop_index("ix_cve_record_ranges_lookup", table_name="cve_record_ranges")
    op.drop_index("ix_cve_record_ranges_cve", table_name="cve_record_ranges")
    op.drop_table("cve_record_ranges")
    op.drop_table("cve_records")
