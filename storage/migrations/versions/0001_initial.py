"""Первоначальная реляционная схема ЛР № 5."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "matrices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.CheckConstraint("size > 0", name="ck_matrix_size"),
    )
    op.create_table(
        "matrix_cells",
        sa.Column("matrix_id", sa.Integer(),
                  sa.ForeignKey("matrices.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("row_index", sa.Integer(), primary_key=True),
        sa.Column("col_index", sa.Integer(), primary_key=True),
        sa.Column("value", sa.Double(), nullable=False),
        sa.CheckConstraint("row_index >= 0 AND col_index >= 0", name="ck_cell_position"),
    )
    op.create_table(
        "symmetry_checks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("matrix_id", sa.Integer(), sa.ForeignKey("matrices.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False,
                  server_default=sa.func.current_timestamp()),
        sa.CheckConstraint("length(title) BETWEEN 1 AND 100", name="ck_check_title"),
        sqlite_autoincrement=True,
    )


def downgrade():
    op.drop_table("symmetry_checks")
    op.drop_table("matrix_cells")
    op.drop_table("matrices")
