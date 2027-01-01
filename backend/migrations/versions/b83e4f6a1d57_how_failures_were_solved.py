"""how failures were solved, and innocent explanations

Revision ID: b83e4f6a1d57
Revises: 7c1d9a54be20
Create Date: 2027-01-01 15:40:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b83e4f6a1d57"
down_revision: str | Sequence[str] | None = "7c1d9a54be20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = (
    ("events", "recovery"),
    ("actions", "recovery"),
    ("decisions", "innocent_explanation"),
)


def upgrade() -> None:
    """Upgrade schema."""
    for table, column in COLUMNS:
        op.add_column(table, sa.Column(column, sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    for table, column in COLUMNS:
        op.drop_column(table, column)
