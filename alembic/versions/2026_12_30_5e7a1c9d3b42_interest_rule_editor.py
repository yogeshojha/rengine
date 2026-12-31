"""Record the account that last changed an interest rule's matcher."""

import sqlalchemy as sa

from alembic import op

revision = "5e7a1c9d3b42"
down_revision = "02a2ea616ddb"
branch_labels = None
depends_on = None

TABLE = "interest_rules"


def upgrade() -> None:
    op.add_column(
        TABLE,
        sa.Column(
            "edited_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")
        ),
    )
    op.execute("UPDATE interest_rules SET edited_by = created_by")


def downgrade() -> None:
    op.drop_column(TABLE, "edited_by")
