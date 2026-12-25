"""Keep one private dashboard mark per reviewer and finding group."""

import sqlalchemy as sa

from alembic import op

revision = "02a2ea616ddb"
down_revision = "bc2ad73167fe"
branch_labels = None
depends_on = None

TABLE = "dashboard_reviews"


def upgrade() -> None:
    # Only the author of a review inherits it. Claims never count as reviews.
    op.add_column(
        TABLE,
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE")),
    )
    op.execute("""
        UPDATE dashboard_reviews SET user_id = actor_id
        WHERE id IN (
            SELECT DISTINCT ON (actor_id, project_id, finding_id) id
            FROM dashboard_reviews
            WHERE actor_id IS NOT NULL AND action IN ('review', 'reopen')
            ORDER BY actor_id, project_id, finding_id, revision DESC
        ) AND reviewed
    """)
    op.execute("DELETE FROM dashboard_reviews WHERE user_id IS NULL")
    op.alter_column(TABLE, "user_id", nullable=False)
    op.drop_index("ix_dashboard_reviews_group", table_name=TABLE)
    for name in ("actor_id", "owner_id", "revision", "action", "reviewed"):
        op.drop_column(TABLE, name)
    op.create_index("ix_dashboard_reviews_project_id", TABLE, ["project_id"])
    op.create_index(
        "ix_dashboard_reviews_user_group",
        TABLE,
        ["user_id", "project_id", "finding_id"],
        unique=True,
    )


def downgrade() -> None:
    # Never expose private marks through an older project's shared history API.
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM dashboard_reviews)")):
        message = "Export and clear private review marks before downgrading."
        raise RuntimeError(message)
    op.drop_index("ix_dashboard_reviews_user_group", table_name=TABLE)
    op.drop_index("ix_dashboard_reviews_project_id", table_name=TABLE)
    op.drop_column(TABLE, "user_id")
    for name in ("actor_id", "owner_id"):
        op.add_column(
            TABLE,
            sa.Column(name, sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        )
    op.add_column(TABLE, sa.Column("revision", sa.Integer(), nullable=False))
    op.add_column(TABLE, sa.Column("action", sa.String(12), nullable=False))
    op.add_column(TABLE, sa.Column("reviewed", sa.Boolean(), nullable=False))
    op.create_index(
        "ix_dashboard_reviews_group",
        TABLE,
        ["project_id", "finding_id", "revision"],
        unique=True,
    )
