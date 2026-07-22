"""Add idempotency key for generated system messages.

Revision ID: 0005_message_idempotency
Revises: 0004_create_messages
Create Date: 2026-07-21
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0005_message_idempotency"
down_revision: str | Sequence[str] | None = "0004_create_messages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing user messages remain valid because this internal key is nullable.
    # Only generated summaries populate it, and the partial index makes retries
    # idempotent without restricting the many null values on normal messages.
    op.add_column(
        "messages",
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
    )
    op.create_index(
        "uq_messages_idempotency_key_not_null",
        "messages",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_messages_idempotency_key_not_null",
        table_name="messages",
    )
    op.drop_column("messages", "idempotency_key")
