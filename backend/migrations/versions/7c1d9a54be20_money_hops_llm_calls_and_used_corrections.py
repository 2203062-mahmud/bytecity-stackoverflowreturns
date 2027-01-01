"""money hops, llm calls and used corrections

Revision ID: 7c1d9a54be20
Revises: b7e4c1a90d22
Create Date: 2027-01-01 15:25:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "7c1d9a54be20"
down_revision: str | Sequence[str] | None = "b7e4c1a90d22"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. Rows from before have no hops and used no corrections."""
    inspector = sa.inspect(op.get_bind())
    for table, column in (("money_flows", "sent_on"), ("decisions", "corrections_used")):
        existing = {item["name"] for item in inspector.get_columns(table)}
        if column not in existing:
            op.add_column(
                table,
                sa.Column(column, postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'")),
            )
    columns = {item["name"] for item in inspector.get_columns("llm_calls")}
    if "message_id" not in columns:
        op.add_column("llm_calls", sa.Column("message_id", sa.Text(), nullable=True))
    indexes = {item["name"] for item in inspector.get_indexes("llm_calls")}
    if "ix_llm_calls_run_id" not in indexes:
        op.create_index(op.f("ix_llm_calls_run_id"), "llm_calls", ["run_id"])
    if "ix_llm_calls_case_id" not in indexes:
        op.create_index(op.f("ix_llm_calls_case_id"), "llm_calls", ["case_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_llm_calls_case_id"), table_name="llm_calls")
    op.drop_index(op.f("ix_llm_calls_run_id"), table_name="llm_calls")
    op.drop_column("llm_calls", "message_id")
    op.drop_column("decisions", "corrections_used")
    op.drop_column("money_flows", "sent_on")
