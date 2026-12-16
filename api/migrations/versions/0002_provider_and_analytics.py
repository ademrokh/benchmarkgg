"""Add game accounts, provider cache, matches, metrics, ratings and benchmarks."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_provider_and_analytics"
down_revision: Union[str, None] = "0001_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "game_accounts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("game", sa.String(length=20), nullable=False),
        sa.Column("game_name", sa.String(length=80), nullable=False),
        sa.Column("tag_line", sa.String(length=20), nullable=False),
        sa.Column("region", sa.String(length=16), nullable=False),
        sa.Column("platform", sa.String(length=16), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "game", "game_name", "tag_line", "region", name="uq_game_account_owner"),
    )
    op.create_index(op.f("ix_game_accounts_user_id"), "game_accounts", ["user_id"], unique=False)
    op.create_index(op.f("ix_game_accounts_game"), "game_accounts", ["game"], unique=False)

    op.create_table(
        "provider_cache",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("cache_key", sa.String(length=512), nullable=False),
        sa.Column("game", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_provider_cache_cache_key"), "provider_cache", ["cache_key"], unique=True)
    op.create_index(op.f("ix_provider_cache_game"), "provider_cache", ["game"], unique=False)
    op.create_index(op.f("ix_provider_cache_expires_at"), "provider_cache", ["expires_at"], unique=False)

    op.create_table(
        "matches",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("game", sa.String(length=20), nullable=False),
        sa.Column("provider_id", sa.String(length=160), nullable=False),
        sa.Column("queue", sa.String(length=60), nullable=False),
        sa.Column("map_name", sa.String(length=100), nullable=True),
        sa.Column("patch", sa.String(length=40), nullable=True),
        sa.Column("played_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("raw_json", sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("game", "provider_id", name="uq_match_provider"),
    )
    op.create_index(op.f("ix_matches_game"), "matches", ["game"], unique=False)
    op.create_index(op.f("ix_matches_played_at"), "matches", ["played_at"], unique=False)

    op.create_table(
        "match_participants",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("match_id", sa.String(length=36), nullable=False),
        sa.Column("game_account_id", sa.String(length=36), nullable=True),
        sa.Column("player_ref", sa.String(length=160), nullable=False),
        sa.Column("character", sa.String(length=100), nullable=False),
        sa.Column("role", sa.String(length=60), nullable=True),
        sa.Column("team", sa.String(length=40), nullable=True),
        sa.Column("result", sa.String(length=20), nullable=False),
        sa.Column("is_tracked", sa.Boolean(), nullable=False),
        sa.Column("stats_json", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["game_account_id"], ["game_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_match_participants_match_id"), "match_participants", ["match_id"], unique=False)
    op.create_index(
        op.f("ix_match_participants_game_account_id"),
        "match_participants",
        ["game_account_id"],
        unique=False,
    )
    op.create_index(op.f("ix_match_participants_player_ref"), "match_participants", ["player_ref"], unique=False)

    op.create_table(
        "metric_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("participant_id", sa.String(length=36), nullable=False),
        sa.Column("metric", sa.String(length=80), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("percentile", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["participant_id"], ["match_participants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("participant_id", "metric", name="uq_metric_participant"),
    )
    op.create_index(
        op.f("ix_metric_snapshots_participant_id"),
        "metric_snapshots",
        ["participant_id"],
        unique=False,
    )

    op.create_table(
        "ratings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("game_account_id", sa.String(length=36), nullable=False),
        sa.Column("game", sa.String(length=20), nullable=False),
        sa.Column("scope", sa.String(length=80), nullable=False),
        sa.Column("overall", sa.Float(), nullable=False),
        sa.Column("categories_json", sa.JSON(), nullable=False),
        sa.Column("explanation_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["game_account_id"], ["game_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ratings_game_account_id"), "ratings", ["game_account_id"], unique=False)

    op.create_table(
        "benchmarks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("game", sa.String(length=20), nullable=False),
        sa.Column("population", sa.String(length=80), nullable=False),
        sa.Column("metric", sa.String(length=80), nullable=False),
        sa.Column("sample_size", sa.Integer(), nullable=False),
        sa.Column("mean", sa.Float(), nullable=False),
        sa.Column("stddev", sa.Float(), nullable=False),
        sa.Column("percentiles_json", sa.JSON(), nullable=True),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("game", "population", "metric", name="uq_benchmark_metric"),
    )
    op.create_index(op.f("ix_benchmarks_game"), "benchmarks", ["game"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_benchmarks_game"), table_name="benchmarks")
    op.drop_table("benchmarks")
    op.drop_index(op.f("ix_ratings_game_account_id"), table_name="ratings")
    op.drop_table("ratings")
    op.drop_index(op.f("ix_metric_snapshots_participant_id"), table_name="metric_snapshots")
    op.drop_table("metric_snapshots")
    op.drop_index(op.f("ix_match_participants_player_ref"), table_name="match_participants")
    op.drop_index(op.f("ix_match_participants_game_account_id"), table_name="match_participants")
    op.drop_index(op.f("ix_match_participants_match_id"), table_name="match_participants")
    op.drop_table("match_participants")
    op.drop_index(op.f("ix_matches_played_at"), table_name="matches")
    op.drop_index(op.f("ix_matches_game"), table_name="matches")
    op.drop_table("matches")
    op.drop_index(op.f("ix_provider_cache_expires_at"), table_name="provider_cache")
    op.drop_index(op.f("ix_provider_cache_game"), table_name="provider_cache")
    op.drop_index(op.f("ix_provider_cache_cache_key"), table_name="provider_cache")
    op.drop_table("provider_cache")
    op.drop_index(op.f("ix_game_accounts_game"), table_name="game_accounts")
    op.drop_index(op.f("ix_game_accounts_user_id"), table_name="game_accounts")
    op.drop_table("game_accounts")
