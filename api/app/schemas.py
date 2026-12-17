from datetime import datetime
from enum import Enum
import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator


class Role(str, Enum):
    CASUAL = "casual"
    PRO = "pro"
    COACH = "coach"
    ORG = "org"


class Game(str, Enum):
    LEAGUE = "league"
    VALORANT = "valorant"


RIOT_ID_PATTERN = re.compile(r"^(?P<game_name>[^#]{1,40})#(?P<tag_line>[A-Za-z0-9]{2,12})$")


class GameAccountCreate(BaseModel):
    game: Game
    riot_id: str = Field(min_length=3, max_length=64)
    region: str = Field(min_length=2, max_length=16)
    platform: str = Field(default="pc", min_length=2, max_length=16)

    @field_validator("riot_id")
    @classmethod
    def validate_riot_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not RIOT_ID_PATTERN.match(cleaned):
            raise ValueError("Riot ID must look like GameName#TAG.")
        return cleaned

    @field_validator("region", "platform")
    @classmethod
    def normalize_choice(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9_-]+", normalized):
            raise ValueError("Value contains unsupported characters.")
        return normalized

    def parsed_riot_id(self) -> tuple[str, str]:
        match = RIOT_ID_PATTERN.match(self.riot_id)
        if match is None:
            raise ValueError("Riot ID must look like GameName#TAG.")
        return match.group("game_name").strip(), match.group("tag_line")


class GameAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    game: Game
    game_name: str
    tag_line: str
    region: str
    platform: str
    verified: bool
    created_at: datetime

    @computed_field
    @property
    def riot_id(self) -> str:
        return f"{self.game_name}#{self.tag_line}"


class ValorantSyncRequest(BaseModel):
    queue: str = Field(default="competitive", min_length=2, max_length=40)
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator("queue")
    @classmethod
    def normalize_queue(cls, value: str) -> str:
        return value.strip().lower()


class LeagueSyncRequest(BaseModel):
    queue: str = Field(default="ranked_solo", min_length=2, max_length=40)
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator("queue")
    @classmethod
    def normalize_queue(cls, value: str) -> str:
        return value.strip().lower()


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
