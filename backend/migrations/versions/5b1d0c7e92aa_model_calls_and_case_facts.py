"""model calls and case facts

Revision ID: 5b1d0c7e92aa
Revises: d4a9c72e15b8
Create Date: 2027-01-01 15:15:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "5b1d0c7e92aa"
down_revision: str | Sequence[str] | None = "d4a9c72e15b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMPTY_LISTS = [
    ("cases", "more_transfers"),
    ("decisions", "unsure_about"),
]


def upgrade() -> None:
    for table, column in EMPTY_LISTS:
        empty = sa.Column(
            column, postgresql.JSONB(), server_default=sa.text("'[]'"), nullable=False
        )
        op.add_column(table, empty)
    op.add_column(
        "documents",
        sa.Column("compiled_by_model", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("actions", sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("actions", sa.Column("problem", sa.Text(), nullable=True))
    # The questions themselves show what was asked, also when one of them failed.
    op.drop_column("cases", "asked_how")
    op.drop_column("cases", "asked_police")


def downgrade() -> None:
    for column in ("asked_police", "asked_how"):
        op.add_column(
            "cases", sa.Column(column, sa.Boolean(), server_default=sa.false(), nullable=False)
        )
    op.drop_column("actions", "problem")
    op.drop_column("actions", "finished_at")
    op.drop_column("documents", "compiled_by_model")
    for table, column in EMPTY_LISTS:
        op.drop_column(table, column)
