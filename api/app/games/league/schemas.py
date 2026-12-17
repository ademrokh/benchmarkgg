from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas import LeagueSyncRequest

__all__ = [
    "ChampionAggregate",
    "Goal",
    "Insight",
    "LeagueMatchSummary",
    "LeagueProfile",
    "LeagueRatingResponse",
    "LeagueStatsResponse",
    "LeagueSummary",
    "LeagueSyncRequest",
    "LeagueSyncResponse",
    "MatchupAggregate",
    "RoleAggregate",
]


class LeagueProfile(BaseModel):
    game_name: str
    tag_line: str
    region: str | None = None
    summoner_level: int | None = None
    profile_icon_id: int | None = None
    profile_icon_url: str | None = None
    ranked: dict[str, Any] = Field(default_factory=dict)
    ddragon_version: str | None = None


class LeagueSummary(BaseModel):
    games: int
    wins: int
    losses: int
    win_rate: float
    kills: int
    deaths: int
    assists: int
    avg_kills: float
    avg_deaths: float
    avg_assists: float
    kda: float
    kd_ratio: float
    total_damage: float
    damage_per_game: float
    damage_per_min: float
    damage_share: float
    cs_total: int
    cs_per_game: float
    cs_per_min: float
    vision_score: float
    vision_score_per_min: float
    gold_per_game: float
    gold_per_min: float
    kill_participation: float
    avg_game_minutes: float
    damage_per_min_stddev: float
    kda_stddev: float


class ChampionAggregate(BaseModel):
    champion: str
    champion_id: str | None = None
    champion_key: str | None = None
    champion_icon: str | None = None
    games: int
    wins: int
    losses: int
    win_rate: float
    kills: int
    deaths: int
    assists: int
    kda: float
    kd_ratio: float
    cs_per_min: float
    cs_per_game: float
    damage_per_min: float
    damage_per_game: float
    vision_score: float
    vision_score_per_min: float
    kill_participation: float
    gold_per_min: float
    primary_role: str | None = None


class RoleAggregate(BaseModel):
    role: str
    label: str
    games: int
    wins: int
    losses: int
    win_rate: float
    kills: int
    deaths: int
    assists: int
    kda: float
    cs_per_min: float
    damage_per_min: float
    vision_score: float
    vision_score_per_min: float
    kill_participation: float
    gold_per_min: float


class MatchupAggregate(BaseModel):
    opponent: str
    opponent_id: str | None = None
    opponent_key: str | None = None
    opponent_icon: str | None = None
    role: str
    role_label: str
    games: int
    wins: int
    losses: int
    win_rate: float
    kda: float


class Insight(BaseModel):
    key: str
    label: str
    status: str
    value: float
    unit: str
    target: float
    progress: float
    message: str
    advice: str


class Goal(BaseModel):
    key: str
    label: str
    current: float
    target: float
    unit: str
    action: str


class LeagueMatchSummary(BaseModel):
    match_id: str
    played_at: datetime
    queue: str
    queue_label: str
    champion: str
    champion_id: str | None = None
    champion_key: str | None = None
    champion_icon: str | None = None
    role: str
    role_label: str
    opponent: str | None = None
    opponent_id: str | None = None
    opponent_key: str | None = None
    opponent_icon: str | None = None
    result: str
    kills: int
    deaths: int
    assists: int
    kda: float
    cs: int
    cs_per_min: float
    damage: float
    damage_per_min: float
    damage_share: float
    vision_score: int
    vision_score_per_min: float
    kill_participation: float
    gold_earned: int
    gold_per_min: float
    duration_seconds: int


class LeagueStatsResponse(BaseModel):
    account_id: str
    source: str = "riot"
    data_source_label: str = "Official Riot Games API data (League of Legends Match-V5)"
    fetched_at: datetime
    filters: dict[str, Any]
    profile: LeagueProfile | None = None
    summary: LeagueSummary
    by_champion: list[ChampionAggregate]
    most_played_champions: list[ChampionAggregate]
    highest_winrate_champions: list[ChampionAggregate]
    lowest_winrate_champions: list[ChampionAggregate]
    by_role: list[RoleAggregate]
    matchups: list[MatchupAggregate]
    matchups_by_role: dict[str, list[MatchupAggregate]]
    best_matchup_by_role: dict[str, MatchupAggregate]
    worst_matchup_by_role: dict[str, MatchupAggregate]
    insights: list[Insight]
    strengths: list[Insight]
    focus_areas: list[Insight]
    improvement_plan: list[Goal]
    matches: list[LeagueMatchSummary]


class LeagueSyncResponse(BaseModel):
    account_id: str
    source: str = "riot"
    profile_game_name: str
    profile_tag_line: str
    queue: str
    matches_fetched: int
    matches_stored: int
    matches_existing: int
    rating_overall: float | None = None
    summoner_level: int | None = None
    profile_icon_id: int | None = None
    ranked: dict[str, Any] = Field(default_factory=dict)
    synced_at: datetime


class LeagueRatingResponse(BaseModel):
    account_id: str
    game: str = "league"
    scope: str
    overall: float
    categories: dict[str, Any]
    explanation: str
    formula: str
    version: str
    source: str
    data_source_label: str = "Official Riot Games API data (League of Legends Match-V5)"
    benchmark_note: str
    generated_at: datetime
