"""Add private VOD reviews and timestamped comments."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_vod_reviews"
down_revision: Union[str, None] = "0006_events_availability"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "vod_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("subject_membership_id", sa.String(length=36), nullable=False),
        sa.Column("created_by_membership_id", sa.String(length=36), nullable=False),
        sa.Column("game", sa.String(length=20), nullable=False),
        sa.Column("video_url", sa.String(length=2048), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_membership_id"], ["organization_memberships.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_membership_id"], ["organization_memberships.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_vod_reviews_organization_id"), "vod_reviews", ["organization_id"], unique=False)
    op.create_index(op.f("ix_vod_reviews_subject_membership_id"), "vod_reviews", ["subject_membership_id"], unique=False)
    op.create_index(
        op.f("ix_vod_reviews_created_by_membership_id"),
        "vod_reviews",
        ["created_by_membership_id"],
        unique=False,
    )
    op.create_index(op.f("ix_vod_reviews_game"), "vod_reviews", ["game"], unique=False)
    op.create_index(op.f("ix_vod_reviews_status"), "vod_reviews", ["status"], unique=False)

    op.create_table(
        "vod_comments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("review_id", sa.String(length=36), nullable=False),
        sa.Column("created_by_membership_id", sa.String(length=36), nullable=False),
        sa.Column("timestamp_ms", sa.Integer(), nullable=False),
        sa.Column("tag", sa.String(length=40), nullable=False),
        sa.Column("body", sa.String(length=2000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["review_id"], ["vod_reviews.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_membership_id"], ["organization_memberships.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_vod_comments_review_id"), "vod_comments", ["review_id"], unique=False)
    op.create_index(
        op.f("ix_vod_comments_created_by_membership_id"),
        "vod_comments",
        ["created_by_membership_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_vod_comments_created_by_membership_id"), table_name="vod_comments")
    op.drop_index(op.f("ix_vod_comments_review_id"), table_name="vod_comments")
    op.drop_table("vod_comments")
    op.drop_index(op.f("ix_vod_reviews_status"), table_name="vod_reviews")
    op.drop_index(op.f("ix_vod_reviews_game"), table_name="vod_reviews")
    op.drop_index(op.f("ix_vod_reviews_created_by_membership_id"), table_name="vod_reviews")
    op.drop_index(op.f("ix_vod_reviews_subject_membership_id"), table_name="vod_reviews")
    op.drop_index(op.f("ix_vod_reviews_organization_id"), table_name="vod_reviews")
    op.drop_table("vod_reviews")
