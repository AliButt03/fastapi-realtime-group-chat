"""Create permanent state for distributed summary workflows.

Revision ID: 0006_summary_runs
Revises: 0005_message_idempotency
Create Date: 2026-07-22
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0006_summary_runs"
down_revision: str | Sequence[str] | None = "0005_message_idempotency"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "summary_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("generated_summary", sa.Text(), nullable=True),
        sa.Column("message_id", sa.BigInteger(), nullable=True),
        sa.Column("error_message", sa.String(length=1000), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'prepared', 'generated', 'saved', "
            "'notified', 'failed')",
            name=op.f("ck_summary_runs_valid_status"),
        ),
        sa.CheckConstraint(
            "window_end > window_start",
            name=op.f("ck_summary_runs_valid_window"),
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name=op.f("fk_summary_runs_group_id_groups"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_summary_runs_message_id_messages"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_summary_runs")),
        sa.UniqueConstraint(
            "group_id",
            "window_start",
            "window_end",
            name="uq_summary_runs_group_window",
        ),
        sa.UniqueConstraint(
            "idempotency_key",
            name=op.f("uq_summary_runs_idempotency_key"),
        ),
    )
    op.create_index(
        "ix_summary_runs_status_id",
        "summary_runs",
        ["status", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_summary_runs_status_id", table_name="summary_runs")
    op.drop_table("summary_runs")
