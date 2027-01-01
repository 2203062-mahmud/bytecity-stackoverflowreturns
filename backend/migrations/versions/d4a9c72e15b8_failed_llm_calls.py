"""failed llm calls

Some databases created llm_calls before it had the column `failed`.

Revision ID: d4a9c72e15b8
Revises: b83e4f6a1d57
Create Date: 2027-01-01 15:47:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4a9c72e15b8"
down_revision: str | Sequence[str] | None = "b83e4f6a1d57"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("llm_calls")}
    if "failed" not in columns:
        op.add_column(
            "llm_calls",
            sa.Column("failed", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    op.alter_column("llm_calls", "run_id", existing_type=sa.Uuid(), nullable=False)


def downgrade() -> None:
    """Downgrade schema. An earlier revision may own the column, so it stays."""
