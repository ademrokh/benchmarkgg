from datetime import datetime
from enum import Enum
import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator, model_validator


class Role(str, Enum):
    CASUAL = "casual"
    PRO = "pro"
    COACH = "coach"
    ORG = "org"


class SelfServiceRole(str, Enum):
    CASUAL = "casual"
    PRO = "pro"


class Game(str, Enum):
    LEAGUE = "league"
    VALORANT = "valorant"


class ThemePreference(str, Enum):
    LIGHT = "light"
    DARK = "dark"


class DashboardDensity(str, Enum):
    COMFORTABLE = "comfortable"
    COMPACT = "compact"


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
    queue: str = Field(default="all", min_length=2, max_length=40)
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator("queue")
    @classmethod
    def normalize_queue(cls, value: str) -> str:
        return value.strip().lower()


class LeagueSyncRequest(BaseModel):
    queue: str = Field(default="all", min_length=2, max_length=40)
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator("queue")
    @classmethod
    def normalize_queue(cls, value: str) -> str:
        return value.strip().lower()


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    role: SelfServiceRole = SelfServiceRole.CASUAL
    display_name: str | None = Field(default=None, max_length=80)

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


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


class UserProfileResponse(UserResponse):
    display_name: str | None = None
    bio: str | None = None
    avatar_url: str | None = None
    preferred_game: Game
    theme: ThemePreference
    dashboard_density: DashboardDensity
    email_product_updates: bool


class UserProfileUpdate(BaseModel):
    role: SelfServiceRole | None = None
    display_name: str | None = Field(default=None, max_length=80)
    bio: str | None = Field(default=None, max_length=280)
    preferred_game: Game | None = None
    theme: ThemePreference | None = None
    dashboard_density: DashboardDensity | None = None
    email_product_updates: bool | None = None

    @field_validator("display_name", "bio")
    @classmethod
    def normalize_profile_text(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def validate_update(self) -> "UserProfileUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one profile setting must be provided.")
        non_nullable_fields = {
            "role",
            "preferred_game",
            "theme",
            "dashboard_density",
            "email_product_updates",
        }
        if any(name in self.model_fields_set and getattr(self, name) is None for name in non_nullable_fields):
            raise ValueError("Role and preference settings cannot be null.")
        return self


class MessageResponse(BaseModel):
    message: str
