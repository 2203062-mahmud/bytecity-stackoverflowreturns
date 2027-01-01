"""money hops, llm calls and used corrections

Revision ID: 7c1d9a54be20
Revises: 42cde3f07577
Create Date: 2027-01-01 15:25:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "7c1d9a54be20"
down_revision: str | Sequence[str] | None = "42cde3f07577"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. Rows from before have no hops and used no corrections."""
    for table, column in (("money_flows", "sent_on"), ("decisions", "corrections_used")):
        op.add_column(
            table,
            sa.Column(column, postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'")),
        )
    op.create_table(
        "llm_calls",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=True),
        sa.Column("message_id", sa.Text(), nullable=True),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Float(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("created_real", sa.DateTime(timezone=True), server_default=sa.text("clock_timestamp()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], name=op.f("fk_llm_calls_case_id"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], name=op.f("fk_llm_calls_run_id"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_calls")),
    )
    op.create_index(op.f("ix_llm_calls_run_id"), "llm_calls", ["run_id"])
    op.create_index(op.f("ix_llm_calls_case_id"), "llm_calls", ["case_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("llm_calls")
    op.drop_column("decisions", "corrections_used")
    op.drop_column("money_flows", "sent_on")
