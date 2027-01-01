"""Add team events, participants, and member availability."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_events_availability"
down_revision: Union[str, None] = "0005_organizations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organization_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=True),
        sa.Column("event_type", sa.String(length=20), nullable=False),
        sa.Column("game", sa.String(length=20), nullable=True),
        sa.Column("starts_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by_membership_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_membership_id"], ["organization_memberships.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_organization_events_organization_id"), "organization_events", ["organization_id"], unique=False)
    op.create_index(op.f("ix_organization_events_starts_at_utc"), "organization_events", ["starts_at_utc"], unique=False)
    op.create_index(op.f("ix_organization_events_ends_at_utc"), "organization_events", ["ends_at_utc"], unique=False)
    op.create_index(
        op.f("ix_organization_events_created_by_membership_id"),
        "organization_events",
        ["created_by_membership_id"],
        unique=False,
    )

    op.create_table(
        "organization_event_participants",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("membership_id", sa.String(length=36), nullable=False),
        sa.Column("response", sa.String(length=20), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["event_id"], ["organization_events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["membership_id"], ["organization_memberships.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "membership_id", name="uq_event_participant"),
    )
    op.create_index(
        op.f("ix_organization_event_participants_event_id"),
        "organization_event_participants",
        ["event_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organization_event_participants_membership_id"),
        "organization_event_participants",
        ["membership_id"],
        unique=False,
    )

    op.create_table(
        "member_availability",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("membership_id", sa.String(length=36), nullable=False),
        sa.Column("starts_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["membership_id"], ["organization_memberships.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_member_availability_organization_id"), "member_availability", ["organization_id"], unique=False)
    op.create_index(op.f("ix_member_availability_membership_id"), "member_availability", ["membership_id"], unique=False)
    op.create_index(op.f("ix_member_availability_starts_at_utc"), "member_availability", ["starts_at_utc"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_member_availability_starts_at_utc"), table_name="member_availability")
    op.drop_index(op.f("ix_member_availability_membership_id"), table_name="member_availability")
    op.drop_index(op.f("ix_member_availability_organization_id"), table_name="member_availability")
    op.drop_table("member_availability")
    op.drop_index(
        op.f("ix_organization_event_participants_membership_id"),
        table_name="organization_event_participants",
    )
    op.drop_index(
        op.f("ix_organization_event_participants_event_id"),
        table_name="organization_event_participants",
    )
    op.drop_table("organization_event_participants")
    op.drop_index(op.f("ix_organization_events_created_by_membership_id"), table_name="organization_events")
    op.drop_index(op.f("ix_organization_events_ends_at_utc"), table_name="organization_events")
    op.drop_index(op.f("ix_organization_events_starts_at_utc"), table_name="organization_events")
    op.drop_index(op.f("ix_organization_events_organization_id"), table_name="organization_events")
    op.drop_table("organization_events")
