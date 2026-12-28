from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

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
    acs: float | None
    kd_ratio: float
    kda: float
    adr: float | None
    headshot_pct: float | None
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
    acs: float | None
    kd_ratio: float
    adr: float | None
    rounds: int
    attack_rounds_won: int
    attack_rounds_played: int
    attack_win_rate: float | None
    defense_rounds_won: int
    defense_rounds_played: int
    defense_win_rate: float | None
    side_games: int


class RoleAggregate(BaseModel):
    role: str
    games: int
    wins: int
    losses: int
    win_rate: float
    acs: float | None
    kd_ratio: float
    adr: float | None


class MatchSummary(BaseModel):
    match_id: str
    provider: str
    played_at: datetime
    queue: str
    map_name: str | None
    agent: str
    result: str
    kills: int
    deaths: int
    assists: int
    acs: float | None
    adr: float | None
    performance_score: float | None = None
    source_format: str | None = None
    damage: float | None
    rounds: int
    headshot_pct: float | None
    first_kills: int | None
    first_deaths: int | None
    kast_pct: float | None


class ValorantMatchTeamDetails(BaseModel):
    team_id: str
    won: bool | None = None
    rounds_won: int = 0
    rounds_lost: int = 0


class ValorantMatchPlayerDetails(BaseModel):
    player_name: str
    tag_line: str | None = None
    team_id: str | None = None
    agent: str
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    score: int = 0
    acs: float | None = None
    damage: float = 0
    adr: float | None = None
    headshot_pct: float | None = None


class ValorantMatchKillDetails(BaseModel):
    killer: str
    victim: str
    assistants: list[str] = Field(default_factory=list)


class ValorantRoundDetails(BaseModel):
    number: int
    winning_team: str | None = None
    winning_side: str | None = None
    first_blood: str | None = None
    plant_by: str | None = None
    defuse_by: str | None = None
    kills: list[ValorantMatchKillDetails] = Field(default_factory=list)


class ValorantMatchDetails(BaseModel):
    match_id: str
    map_name: str
    queue: str
    played_at: datetime
    duration_ms: int | None = None
    patch: str | None = None
    teams: list[ValorantMatchTeamDetails] = Field(default_factory=list)
    players: list[ValorantMatchPlayerDetails] = Field(default_factory=list)
    rounds: list[ValorantRoundDetails] = Field(default_factory=list)


class ValorantSummary(BaseModel):
    games: int
    wins: int
    losses: int
    draws: int = 0
    win_rate: float
    rounds: int
    acs: float | None
    adr: float | None
    kd_ratio: float
    kda: float
    headshot_pct: float | None
    kast_pct: float | None
    kill_participation: float | None
    first_kill_death_ratio: float | None
    first_kill_share: float | None
    clutch_rate: float | None
    acs_stddev: float | None
    kda_stddev: float


class ValorantStatsResponse(BaseModel):
    account_id: str
    source: str = "henrik"
    data_source_label: str = "HenrikDev public Valorant API data"
    fetched_at: datetime
    filters: dict[str, Any]
    available_queues: list[str] = Field(default_factory=list)
    summary: ValorantSummary
    by_agent: list[AgentAggregate]
    by_map: list[MapAggregate]
    by_role: list[RoleAggregate]
    matches: list[MatchSummary]


class ValorantSyncResponse(BaseModel):
    account_id: str
    source: str = "henrik"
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
    data_source_label: str = "HenrikDev public Valorant API data"
    benchmark_note: str
    generated_at: datetime


class ScoreboardPlayerRow(BaseModel):
    player_name: str = Field(default="", max_length=80)
    team: str = Field(default="team_a", pattern="^(team_a|team_b)$")
    agent: str | None = Field(default=None, max_length=60)
    acs: float | None = Field(default=None, ge=0, le=1000)
    performance_score: float | None = Field(default=None, ge=0, le=5000)
    kills: int | None = Field(default=None, ge=0, le=100)
    deaths: int | None = Field(default=None, ge=0, le=100)
    assists: int | None = Field(default=None, ge=0, le=100)
    adr: float | None = Field(default=None, ge=0, le=1000)
    headshot_pct: float | None = Field(default=None, ge=0, le=100)
    kast_pct: float | None = Field(default=None, ge=0, le=100)
    first_kills: int | None = Field(default=None, ge=0, le=100)
    first_deaths: int | None = Field(default=None, ge=0, le=100)
    trades: int | None = Field(default=None, ge=0, le=100)
    plants: int | None = Field(default=None, ge=0, le=100)
    defuses: int | None = Field(default=None, ge=0, le=100)
    multi_kills: int | None = Field(default=None, ge=0, le=100)


class ScoreboardConfirmation(BaseModel):
    source_format: str = Field(pattern="^(ingame|tracker_gg)$")
    map_name: str = Field(default="", max_length=100)
    queue: str = Field(default="", max_length=40)
    played_at: datetime | None = None
    team_a_rounds: int | None = Field(default=None, ge=0, le=50)
    team_b_rounds: int | None = Field(default=None, ge=0, le=50)
    tracked_player_index: int | None = Field(default=None, ge=0, le=19)
    players: list[ScoreboardPlayerRow] = Field(default_factory=list, max_length=20)


class ScoreboardExtractionResponse(BaseModel):
    source_format: str
    map_name: str | None = None
    queue: str | None = None
    played_at: datetime | None = None
    team_a_rounds: int | None = None
    team_b_rounds: int | None = None
    tracked_player_index: int | None = None
    players: list[ScoreboardPlayerRow] = Field(default_factory=list, max_length=20)
    validation_errors: list[str] = Field(default_factory=list)


class ScoreboardValidationResponse(BaseModel):
    validation_errors: list[str]


class ScoreboardConfirmationResponse(BaseModel):
    match_id: str
    source: str
    player_name: str
    rating_overall: float | None = None
    image_retained: bool = False
    saved_at: datetime


class SavedScoreboardEditResponse(ScoreboardConfirmation):
    match_id: str


class ScoreboardAnalysisContent(BaseModel):
    summary: str = Field(min_length=1, max_length=500)
    strengths: list[str] = Field(default_factory=list, max_length=3)
    focus_areas: list[str] = Field(min_length=1, max_length=3)
    next_steps: list[str] = Field(min_length=1, max_length=3)


class ScoreboardAnalysisResponse(ScoreboardAnalysisContent):
    match_id: str


class SavedScoreboardMatch(BaseModel):
    match_id: str
    played_at: datetime
    queue: str
    map_name: str
    agent: str
    result: Literal["win", "loss", "draw"]
    source_format: Literal["ingame", "tracker_gg"]
    kills: int | None = None
    deaths: int | None = None
    assists: int | None = None
