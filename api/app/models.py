from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def new_id() -> str:
    return str(uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="casual", nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    bio: Mapped[str | None] = mapped_column(String(280), nullable=True)
    avatar_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    preferred_game: Mapped[str] = mapped_column(String(20), default="valorant", nullable=False)
    theme: Mapped[str] = mapped_column(String(10), default="light", nullable=False)
    dashboard_density: Mapped[str] = mapped_column(String(20), default="comfortable", nullable=False)
    email_product_updates: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    refresh_sessions: Mapped[list["RefreshSession"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user: Mapped[User] = relationship(back_populates="refresh_sessions")


class DeletedNeonIdentity(Base):
    __tablename__ = "deleted_neon_identities"

    subject_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    deleted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class GameAccount(Base):
    __tablename__ = "game_accounts"
    __table_args__ = (
        UniqueConstraint("user_id", "game", "game_name", "tag_line", "region", name="uq_game_account_owner"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    game: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    game_name: Mapped[str] = mapped_column(String(80), nullable=False)
    tag_line: Mapped[str] = mapped_column(String(20), nullable=False)
    region: Mapped[str] = mapped_column(String(16), nullable=False)
    platform: Mapped[str] = mapped_column(String(16), default="pc", nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ProviderCache(Base):
    __tablename__ = "provider_cache"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    cache_key: Mapped[str] = mapped_column(String(512), unique=True, index=True, nullable=False)
    game: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    payload: Mapped[object | None] = mapped_column(JSON, nullable=True)
    status_code: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("game", "provider_id", name="uq_match_provider"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    game: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    provider_id: Mapped[str] = mapped_column(String(160), nullable=False)
    queue: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    map_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    patch: Mapped[str | None] = mapped_column(String(40), nullable=True)
    played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="riot", nullable=False)
    raw_json: Mapped[object | None] = mapped_column(JSON, nullable=True)
    participants: Mapped[list["MatchParticipant"]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
    )


class MatchParticipant(Base):
    __tablename__ = "match_participants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    match_id: Mapped[str] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True, nullable=False)
    game_account_id: Mapped[str | None] = mapped_column(
        ForeignKey("game_accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    player_ref: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    character: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str | None] = mapped_column(String(60), nullable=True)
    team: Mapped[str | None] = mapped_column(String(40), nullable=True)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    is_tracked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    stats_json: Mapped[object | None] = mapped_column(JSON, nullable=True)
    match: Mapped[Match] = relationship(back_populates="participants")
    metric_snapshots: Mapped[list["MetricSnapshot"]] = relationship(
        back_populates="participant",
        cascade="all, delete-orphan",
    )


class MetricSnapshot(Base):
    __tablename__ = "metric_snapshots"
    __table_args__ = (UniqueConstraint("participant_id", "metric", name="uq_metric_participant"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    participant_id: Mapped[str] = mapped_column(
        ForeignKey("match_participants.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    metric: Mapped[str] = mapped_column(String(80), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    participant: Mapped[MatchParticipant] = relationship(back_populates="metric_snapshots")


class Rating(Base):
    __tablename__ = "ratings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    game_account_id: Mapped[str] = mapped_column(
        ForeignKey("game_accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    game: Mapped[str] = mapped_column(String(20), nullable=False)
    scope: Mapped[str] = mapped_column(String(80), default="recent", nullable=False)
    overall: Mapped[float] = mapped_column(Float, nullable=False)
    categories_json: Mapped[object] = mapped_column(JSON, nullable=False)
    explanation_json: Mapped[object] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class Benchmark(Base):
    __tablename__ = "benchmarks"
    __table_args__ = (UniqueConstraint("game", "population", "metric", name="uq_benchmark_metric"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    game: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    population: Mapped[str] = mapped_column(String(80), default="overall", nullable=False)
    metric: Mapped[str] = mapped_column(String(80), nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mean: Mapped[float] = mapped_column(Float, nullable=False)
    stddev: Mapped[float] = mapped_column(Float, nullable=False)
    percentiles_json: Mapped[object | None] = mapped_column(JSON, nullable=True)
    source: Mapped[str] = mapped_column(String(120), default="configured_reference", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
