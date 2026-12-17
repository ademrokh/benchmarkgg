from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


GAME_LEAGUE = "league"
GAME_VALORANT = "valorant"
SUPPORTED_GAMES = (GAME_LEAGUE, GAME_VALORANT)


class ProviderError(Exception):
    """Base error for data-provider failures."""


class ProviderBlockedError(ProviderError):
    """Raised when a source responds with 429 or robots.txt forbids access."""


class ProviderAuthorizationError(ProviderError):
    """Raised when provider credentials or product approval do not grant access."""


class ProviderNotFoundError(ProviderError):
    """Raised when a profile or resource does not exist at the source."""


class ProviderUnavailableError(ProviderError):
    """Raised for timeouts, 5xx responses, and unparseable payloads."""


class NormalizedModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class PlayerProfile(NormalizedModel):
    game: str
    provider: str
    game_name: str
    tag_line: str
    region: str = ""
    platform: str = "pc"
    external_id: str | None = None
    level: int | None = None
    competitive_tier: int | None = None
    rank_name: str | None = None
    season_id: str | None = None
    queue_id: str | None = None
    most_character_id: str | None = None
    source_url: str | None = None
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    character_names: dict[str, str] = Field(default_factory=dict)
    map_names: dict[str, str] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class NormalizedMatch(NormalizedModel):
    game: str
    provider: str
    external_id: str
    player_ref: str = ""
    queue: str = ""
    map_id: str | None = None
    map_name: str | None = None
    patch: str | None = None
    played_at: datetime
    duration_ms: int | None = None
    character_id: str | None = None
    character: str
    role: str | None = None
    team_id: str | None = None
    result: Literal["win", "loss", "draw"] = "loss"
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    rounds: int = 0
    won_rounds: int = 0
    acs: float = 0.0
    score: float = 0.0
    damage: float = 0.0
    damage_taken: float = 0.0
    headshots: int = 0
    bodyshots: int = 0
    legshots: int = 0
    first_kills: int = 0
    first_deaths: int = 0
    team_kills: int = 0
    kast_rounds: int = 0
    bomb_plantings: int = 0
    bomb_defusings: int = 0
    aces: int = 0
    clutches: int = 0
    multi_kills: int = 0
    performance_score: float | None = None
    op_score: int | None = None
    round_results: str | None = None
    # League of Legends specific fields (optional so Valorant matches remain unchanged).
    cs: int = 0
    vision_score: int = 0
    gold_earned: int = 0
    team_damage: float = 0.0
    team_position: str | None = None
    game_duration_seconds: int = 0
    game_mode: str | None = None
    champion_key: str | None = None
    champion_icon: str | None = None
    opponent_champion: str | None = None
    opponent_champion_id: str | None = None
    opponent_champion_key: str | None = None
    opponent_champion_icon: str | None = None
    objective_damage: float = 0.0
    turret_kills: int = 0
    inhibitor_kills: int = 0
    double_kills: int = 0
    triple_kills: int = 0
    quadra_kills: int = 0
    penta_kills: int = 0
    wards_placed: int = 0
    wards_killed: int = 0
    control_wards_bought: int = 0
    players: list[dict[str, Any]] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)
    source_url: str | None = None


class NormalizedCharacterStats(NormalizedModel):
    game: str
    provider: str
    character_id: str | None = None
    character: str
    role: str | None = None
    games: int = 0
    wins: int = 0
    losses: int = 0
    draws: int = 0
    rounds: int = 0
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    acs: float | None = None
    damage: int = 0
    headshots: int = 0
    bodyshots: int = 0
    legshots: int = 0
    score: int | None = None
    performance_score: float | None = None


class GameProvider(ABC):
    """Common interface implemented by every game data adapter.

    League and Valorant adapters implement this contract so ingestion, caching,
    persistence and rating code can treat both games the same way.
    """

    game: str
    provider_name: str

    @abstractmethod
    async def fetch_profile(self, game_name: str, tag_line: str, **kwargs: Any) -> PlayerProfile:
        """Fetch and normalize a player's public profile."""

    @abstractmethod
    async def fetch_matches(
        self,
        game_name: str,
        tag_line: str,
        *,
        queue: str = "competitive",
        limit: int = 20,
        **kwargs: Any,
    ) -> list[NormalizedMatch]:
        """Fetch and normalize recent matches for the player."""

    @abstractmethod
    async def fetch_agent_or_champion_stats(
        self,
        game_name: str,
        tag_line: str,
        *,
        queue: str = "competitive",
        **kwargs: Any,
    ) -> list[NormalizedCharacterStats]:
        """Fetch aggregated per-agent/per-champion statistics."""
