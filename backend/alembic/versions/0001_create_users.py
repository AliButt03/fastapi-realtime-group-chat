"""Create the users table for local and future OIDC identities.

Revision ID: 0001_create_users
Revises:
Create Date: 2026-07-19
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0001_create_users"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("provider", sa.String(length=50), nullable=True),
        sa.Column("provider_sub", sa.String(length=255), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "email = lower(email)",
            name="ck_users_email_normalized",
        ),
        sa.CheckConstraint(
            "(password_hash IS NOT NULL AND provider IS NULL "
            "AND provider_sub IS NULL) OR "
            "(password_hash IS NULL AND provider IS NOT NULL "
            "AND provider_sub IS NOT NULL)",
            name="ck_users_identity_source",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index(
        "uq_users_provider_sub",
        "users",
        ["provider", "provider_sub"],
        unique=True,
        postgresql_where=sa.text(
            "provider IS NOT NULL AND provider_sub IS NOT NULL"
        ),
    )


def downgrade() -> None:
    op.drop_index("uq_users_provider_sub", table_name="users")
    op.drop_table("users")
