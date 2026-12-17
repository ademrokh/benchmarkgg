"""Add provider account id for verified Riot account ownership."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_game_account_provider_id"
down_revision: Union[str, None] = "0002_provider_and_analytics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("game_accounts") as batch_op:
        batch_op.add_column(sa.Column("provider_account_id", sa.String(length=160), nullable=True))
        batch_op.create_index(
            op.f("ix_game_accounts_provider_account_id"),
            ["provider_account_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("game_accounts") as batch_op:
        batch_op.drop_index(op.f("ix_game_accounts_provider_account_id"))
        batch_op.drop_column("provider_account_id")
