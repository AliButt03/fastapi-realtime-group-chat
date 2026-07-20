"""Store `local` explicitly as the provider for password users.

Revision ID: 0002_explicit_local_provider
Revises: 0001_create_users
Create Date: 2026-07-19
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0002_explicit_local_provider"
down_revision: str | Sequence[str] | None = "0001_create_users"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_users_identity_source", "users", type_="check")
    op.execute(
        "UPDATE users SET provider = 'local' "
        "WHERE password_hash IS NOT NULL AND provider IS NULL"
    )
    op.alter_column(
        "users",
        "provider",
        existing_type=sa.String(length=50),
        nullable=False,
    )
    op.create_check_constraint(
        "ck_users_identity_source",
        "users",
        "(provider = 'local' AND password_hash IS NOT NULL "
        "AND provider_sub IS NULL) OR "
        "(provider <> 'local' AND password_hash IS NULL "
        "AND provider_sub IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_identity_source", "users", type_="check")
    op.alter_column(
        "users",
        "provider",
        existing_type=sa.String(length=50),
        nullable=True,
    )
    op.execute("UPDATE users SET provider = NULL WHERE provider = 'local'")
    op.create_check_constraint(
        "ck_users_identity_source",
        "users",
        "(password_hash IS NOT NULL AND provider IS NULL "
        "AND provider_sub IS NULL) OR "
        "(password_hash IS NULL AND provider IS NOT NULL "
        "AND provider_sub IS NOT NULL)",
    )
