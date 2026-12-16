from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Role(str, Enum):
    CASUAL = "casual"
    PRO = "pro"
    COACH = "coach"
    ORG = "org"


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    role: Role
    email_verified: bool
    created_at: datetime


class MessageResponse(BaseModel):
    message: str


class RiotAccountResponse(BaseModel):
    puuid: str
    game_name: str
    tag_line: str


class ValorantMatchReference(BaseModel):
    match_id: str


class ValorantMatchListResponse(BaseModel):
    puuid: str
    start: int
    count: int
    match_ids: list[str]


class ValorantPlayerResponse(BaseModel):
    puuid: str
    team_id: str
    character_id: str | None = None
    competitive_tier: int | None = None
    account_level: int | None = None


class ValorantMatchResponse(BaseModel):
    match_id: str
    map_id: str
    map_name: str
    queue_id: str | None = None
    game_start_millis: int | None = None
    game_length_millis: int | None = None
    players: list[ValorantPlayerResponse]
    teams: list[dict]


class ValorantMapStat(BaseModel):
    map_id: str
    map_name: str
    matches: int
    wins: int
    losses: int
    win_rate: float
    rounds_won: int
    rounds_played: int
    round_win_rate: float
    attack_rounds_played: int
    attack_rounds_won: int
    attack_win_rate: float | None
    defense_rounds_played: int
    defense_rounds_won: int
    defense_win_rate: float | None
    side_data_available: bool
