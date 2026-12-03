"""Индекс для хронологической сортировки истории."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_symmetry_checks_created_at", "symmetry_checks", ["created_at", "id"])


def downgrade():
    op.drop_index("ix_symmetry_checks_created_at", table_name="symmetry_checks")
