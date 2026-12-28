"""Add account profiles and preferences."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_account_profiles"
down_revision: Union[str, None] = "0003_deleted_neon_identities"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("display_name", sa.String(length=80), nullable=True))
    op.add_column("users", sa.Column("bio", sa.String(length=280), nullable=True))
    op.add_column("users", sa.Column("avatar_key", sa.String(length=200), nullable=True))
    op.add_column(
        "users",
        sa.Column("preferred_game", sa.String(length=20), server_default="valorant", nullable=False),
    )
    op.add_column("users", sa.Column("theme", sa.String(length=10), server_default="light", nullable=False))
    op.add_column(
        "users",
        sa.Column("dashboard_density", sa.String(length=20), server_default="comfortable", nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("email_product_updates", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "email_product_updates")
    op.drop_column("users", "dashboard_density")
    op.drop_column("users", "theme")
    op.drop_column("users", "preferred_game")
    op.drop_column("users", "avatar_key")
    op.drop_column("users", "bio")
    op.drop_column("users", "display_name")
