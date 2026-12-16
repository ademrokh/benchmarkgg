from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="allow",
    )


class RawPlayerStatistics(CamelModel):
    game_count: int = 0
    rounds: int = 0
    score: int = 0
    acs: float = 0.0
    performance_score: float | None = None
    game_length_seconds: int = 0
    wins: int = 0
    draws: int = 0
    defeats: int = 0
    damage: int = 0
    head_shots: int = 0
    body_shots: int = 0
    leg_shots: int = 0
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    most_kills: int = 0
    won_rounds: int = 0
    kast_rounds: int = 0
    damage_taken: int = 0
    op_score: int | None = None


class RawCharacterStatistics(CamelModel):
    character_id: str
    game_length_seconds: int = 0
    game_count: int = 0
    wins: int = 0
    draws: int = 0
    defeats: int = 0
    rounds: int = 0
    score: int = 0
    acs: float = 0.0
    performance_score: float | None = None
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    head_shots: int = 0
    body_shots: int = 0
    leg_shots: int = 0
    damage: int = 0


class RawMapStatistics(CamelModel):
    map_id: str
    game_count: int = 0
    rounds: int = 0
    wins: int = 0
    draws: int = 0
    defeats: int = 0
    score: int = 0
    acs: float = 0.0
    performance_score: float | None = None
    kills: int = 0
    deaths: int = 0
    damage: int = 0


class RawRoleStatistics(CamelModel):
    character_role_id: str
    game_length_seconds: int = 0
    game_count: int = 0
    wins: int = 0
    draws: int = 0
    defeats: int = 0
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    damage: int = 0
    head_shots: int = 0
    body_shots: int = 0
    leg_shots: int = 0


class ValorantStatsPayload(CamelModel):
    game_name: str
    tag_line: str
    platform: str = "pc"
    competitive_tier: int | None = None
    player_statistics: RawPlayerStatistics
    player_character_statistics: list[RawCharacterStatistics] = Field(default_factory=list)
    player_map_statistics: list[RawMapStatistics] = Field(default_factory=list)
    player_role_statistics: list[RawRoleStatistics] = Field(default_factory=list)
    player_weapon_statistics: list[dict[str, Any]] = Field(default_factory=list)


class RawValorantMatch(CamelModel):
    puuid: str | None = None
    season_id: str | None = None
    match_id: str
    queue_id: str = ""
    platform: str = "pc"
    game_start_date_time: datetime
    game_length_millis: int | None = None
    character_id: str | None = None
    map_id: str | None = None
    tier_id: int | None = None
    round_results: str | None = None
    won: bool = False
    draw: bool = False
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    team_kills: int = 0
    first_kills: int = 0
    first_deaths: int = 0
    score: float = 0.0
    acs: float = 0.0
    performance_score: float | None = None
    damage: float = 0.0
    damage_taken: float = 0.0
    rounds: int = 0
    team_id: int | None = None
    head_shots: int = 0
    body_shots: int = 0
    leg_shots: int = 0
    bomb_plantings: int = 0
    bomb_defusings: int = 0
    ace_count: int = 0
    clutch_count: int = 0
    multi_kills: int = 0
    op_score: int | None = None
    party_no: int | None = None
    won_rounds: int = 0
    kast_rounds: int = 0
    players: list[dict[str, Any]] = Field(default_factory=list)


class AgentAggregate(BaseModel):
    agent: str
    role: str | None = None
    games: int
    wins: int
    losses: int
    draws: int = 0
    win_rate: float
    acs: float
    kd_ratio: float
    kda: float
    adr: float
    headshot_pct: float
    kills: int
    deaths: int
    assists: int
    rounds: int
    rps: float


class MapAggregate(BaseModel):
    map_name: str
    games: int
    wins: int
    losses: int
    win_rate: float
    acs: float
    kd_ratio: float
    adr: float
    rounds: int


class RoleAggregate(BaseModel):
    role: str
    games: int
    wins: int
    losses: int
    win_rate: float
    acs: float
    kd_ratio: float
    adr: float


class MatchSummary(BaseModel):
    match_id: str
    played_at: datetime
    queue: str
    map_name: str | None
    agent: str
    result: str
    kills: int
    deaths: int
    assists: int
    acs: float
    adr: float
    damage: float
    rounds: int
    headshot_pct: float
    first_kills: int
    first_deaths: int
    kast_pct: float


class ValorantSummary(BaseModel):
    games: int
    wins: int
    losses: int
    draws: int = 0
    win_rate: float
    rounds: int
    acs: float
    adr: float
    kd_ratio: float
    kda: float
    headshot_pct: float
    kast_pct: float
    kill_participation: float
    first_kill_death_ratio: float
    first_kill_share: float
    clutch_rate: float
    acs_stddev: float
    kda_stddev: float


class ValorantStatsResponse(BaseModel):
    account_id: str
    source: str = "riot"
    data_source_label: str = "Official Riot Games API data (player opt-in required)"
    fetched_at: datetime
    filters: dict[str, Any]
    summary: ValorantSummary
    by_agent: list[AgentAggregate]
    by_map: list[MapAggregate]
    by_role: list[RoleAggregate]
    matches: list[MatchSummary]


class ValorantSyncResponse(BaseModel):
    account_id: str
    source: str = "op.gg"
    profile_game_name: str
    profile_tag_line: str
    queue: str
    matches_fetched: int
    matches_stored: int
    matches_existing: int
    rating_overall: float | None = None
    synced_at: datetime


class ValorantRatingResponse(BaseModel):
    account_id: str
    game: str = "valorant"
    scope: str
    overall: float
    categories: dict[str, Any]
    explanation: str
    formula: str
    version: str
    source: str
    data_source_label: str = "Scraped from op.gg (unofficial, public profile data)"
    benchmark_note: str
    generated_at: datetime
