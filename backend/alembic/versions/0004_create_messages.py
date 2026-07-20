"""Create messages.

Revision ID: 0004_create_messages
Revises: 0003_groups_memberships
Create Date: 2026-07-19
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0004_create_messages"
down_revision: str | Sequence[str] | None = "0003_groups_memberships"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "messages",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("sender_id", sa.BigInteger(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "message_type",
            sa.String(length=20),
            server_default=sa.text("'user'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "message_type IN ('user', 'system')",
            name="valid_type",
        ),
        sa.CheckConstraint("btrim(content) <> ''", name="content_not_blank"),
        sa.CheckConstraint(
            "char_length(content) <= 4000",
            name="content_length",
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name="fk_messages_group_id_groups",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["sender_id"],
            ["users.id"],
            name="fk_messages_sender_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_messages"),
    )
    op.create_index(
        "ix_messages_group_id_id",
        "messages",
        ["group_id", "id"],
        unique=False,
    )
    op.create_index(
        "ix_messages_created_at_group_id",
        "messages",
        ["created_at", "group_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_messages_created_at_group_id", table_name="messages")
    op.drop_index("ix_messages_group_id_id", table_name="messages")
    op.drop_table("messages")
