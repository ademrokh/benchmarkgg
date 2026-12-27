"""Prevent deleted Neon identities from recreating application profiles."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_deleted_neon_identities"
down_revision: Union[str, None] = "0002_provider_and_analytics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "deleted_neon_identities",
        sa.Column("subject_hash", sa.String(length=64), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("subject_hash"),
    )


def downgrade() -> None:
    op.drop_table("deleted_neon_identities")
