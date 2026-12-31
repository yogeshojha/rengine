"""Key each built-in scan engine so a project can hold several."""

import sqlalchemy as sa

from alembic import op

revision = "8c4d2e6f1a35"
down_revision = "5e7a1c9d3b42"
branch_labels = None
depends_on = None

TABLE = "scan_engines"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("builtin_key", sa.String(length=64)))
    op.execute("UPDATE scan_engines SET builtin_key = 'default' WHERE builtin")
    op.drop_index("ux_scan_engines_builtin_project", table_name=TABLE)
    op.create_index(
        "ux_scan_engines_builtin_key",
        TABLE,
        ["project_id", "builtin_key"],
        unique=True,
        postgresql_where="builtin",
    )
    op.create_check_constraint(
        "ck_scan_engines_builtin_key", TABLE, "builtin = (builtin_key IS NOT NULL)"
    )


def downgrade() -> None:
    op.drop_constraint("ck_scan_engines_builtin_key", TABLE)
    op.drop_index("ux_scan_engines_builtin_key", table_name=TABLE)
    op.execute("UPDATE scan_engines SET builtin = false WHERE builtin_key <> 'default'")
    op.create_index(
        "ux_scan_engines_builtin_project",
        TABLE,
        ["project_id"],
        unique=True,
        postgresql_where="builtin",
    )
    op.drop_column(TABLE, "builtin_key")
