from datetime import datetime
from enum import Enum
import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator, model_validator

from app.core.timezones import require_aware_utc, validate_iana_timezone
from app.services.vod_urls import validate_vod_url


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


# US-14: organizations, memberships, invitations, roster links.


class OrganizationRole(str, Enum):
    OWNER = "owner"
    MANAGER = "manager"
    COACH = "coach"
    PLAYER = "player"


class InvitableRole(str, Enum):
    MANAGER = "manager"
    COACH = "coach"
    PLAYER = "player"


class MembershipStatus(str, Enum):
    ACTIVE = "active"
    REMOVED = "removed"


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=140)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Organization name is required.")
        return cleaned

    @field_validator("slug")
    @classmethod
    def normalize_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", cleaned):
            raise ValueError("Slug must contain lowercase letters, numbers, and single hyphens.")
        return cleaned


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=140)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Organization name is required.")
        return cleaned

    @field_validator("slug")
    @classmethod
    def normalize_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", cleaned):
            raise ValueError("Slug must contain lowercase letters, numbers, and single hyphens.")
        return cleaned

    @model_validator(mode="after")
    def validate_update(self) -> "OrganizationUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one organization field must be provided.")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Organization fields cannot be null.")
        return self


class OrganizationResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime
    membership_id: UUID
    role: OrganizationRole


class OrganizationGameAccountResponse(BaseModel):
    id: UUID
    game: Game
    game_name: str
    tag_line: str
    region: str
    platform: str
    verified: bool

    @computed_field
    @property
    def riot_id(self) -> str:
        return f"{self.game_name}#{self.tag_line}"


class OrganizationMemberResponse(BaseModel):
    id: UUID
    organization_id: UUID
    user_id: UUID
    email: EmailStr
    display_name: str | None = None
    role: OrganizationRole
    status: MembershipStatus
    joined_at: datetime
    created_at: datetime
    game_accounts: list[OrganizationGameAccountResponse] = Field(default_factory=list)


class OrganizationMemberUpdate(BaseModel):
    role: OrganizationRole | None = None
    status: MembershipStatus | None = None

    @model_validator(mode="after")
    def validate_update(self) -> "OrganizationMemberUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one membership field must be provided.")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Membership fields cannot be null.")
        return self


class OrganizationGameAccountsReplace(BaseModel):
    game_account_ids: list[UUID] = Field(default_factory=list, max_length=20)

    @field_validator("game_account_ids")
    @classmethod
    def dedupe_ids(cls, value: list[UUID]) -> list[UUID]:
        seen: set[str] = set()
        result: list[UUID] = []
        for item in value:
            key = str(item)
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result


class OrganizationInvitationCreate(BaseModel):
    email: EmailStr
    role: InvitableRole

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class OrganizationInvitationStatus(str, Enum):
    PENDING = "pending"
    EXPIRED = "expired"
    ACCEPTED = "accepted"
    REVOKED = "revoked"


class OrganizationInvitationResponse(BaseModel):
    id: UUID
    organization_id: UUID
    email: EmailStr
    role: InvitableRole
    invited_by_membership_id: UUID
    expires_at: datetime
    created_at: datetime
    accepted_at: datetime | None = None
    accepted_by_user_id: UUID | None = None
    revoked_at: datetime | None = None
    status: OrganizationInvitationStatus
    accept_url: str | None = None


class OrganizationInvitationAcceptResponse(BaseModel):
    membership: OrganizationMemberResponse
    organization_id: UUID
    already_accepted: bool = False


class OrganizationOwnershipTransferRequest(BaseModel):
    new_owner_membership_id: UUID


# US-15: team calendar, availability, and conflicts.


def _normalize_aware(value: datetime) -> datetime:
    return require_aware_utc(value)


class EventType(str, Enum):
    SCRIM = "scrim"
    PRACTICE = "practice"
    REST = "rest"
    OTHER = "other"


class EventStatus(str, Enum):
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"


class ParticipantResponseStatus(str, Enum):
    INVITED = "invited"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class ParticipantDecision(str, Enum):
    ACCEPTED = "accepted"
    DECLINED = "declined"


class AvailabilityKind(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class ConflictType(str, Enum):
    EVENT = "event"
    UNAVAILABLE = "unavailable"


class EventConflictSummary(BaseModel):
    type: ConflictType
    membership_id: UUID
    member_name: str | None = None
    starts_at: datetime
    ends_at: datetime
    event_id: UUID | None = None
    availability_id: UUID | None = None
    title: str | None = None
    note: str | None = None
    message: str


class OrganizationEventBase(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    event_type: EventType
    game: Game | None = None
    starts_at: datetime
    ends_at: datetime
    timezone: str = Field(min_length=1, max_length=80)
    participant_membership_ids: list[UUID] = Field(default_factory=list, max_length=200)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Title is required.")
        return cleaned

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_aware(cls, value: datetime) -> datetime:
        return _normalize_aware(value)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return validate_iana_timezone(value)

    @field_validator("participant_membership_ids")
    @classmethod
    def dedupe_participants(cls, value: list[UUID]) -> list[UUID]:
        seen: set[str] = set()
        result: list[UUID] = []
        for item in value:
            key = str(item)
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    @model_validator(mode="after")
    def validate_interval(self) -> "OrganizationEventBase":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        return self


class OrganizationEventCreate(OrganizationEventBase):
    confirm_conflicts: bool = False


class OrganizationEventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    event_type: EventType | None = None
    game: Game | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=80)
    participant_membership_ids: list[UUID] | None = Field(default=None, max_length=200)
    confirm_conflicts: bool = False

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Title is required.")
        return cleaned

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_aware(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _normalize_aware(value)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_iana_timezone(value)

    @field_validator("participant_membership_ids")
    @classmethod
    def dedupe_participants(cls, value: list[UUID] | None) -> list[UUID] | None:
        if value is None:
            return None
        seen: set[str] = set()
        result: list[UUID] = []
        for item in value:
            key = str(item)
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    @model_validator(mode="after")
    def validate_update(self) -> "OrganizationEventUpdate":
        editable = self.model_fields_set - {"confirm_conflicts", "game", "description"}
        if not editable and "game" not in self.model_fields_set and "description" not in self.model_fields_set:
            raise ValueError("At least one event field must be provided.")
        non_nullable = {
            "title",
            "event_type",
            "starts_at",
            "ends_at",
            "timezone",
            "participant_membership_ids",
        }
        if any(name in self.model_fields_set and getattr(self, name) is None for name in non_nullable):
            raise ValueError("Event fields cannot be null.")
        if self.starts_at is not None and self.ends_at is not None and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        return self


class OrganizationEventParticipantResponse(BaseModel):
    id: UUID
    membership_id: UUID
    user_id: UUID
    email: EmailStr
    display_name: str | None = None
    role: OrganizationRole
    response: ParticipantResponseStatus
    responded_at: datetime | None = None


class OrganizationEventResponse(BaseModel):
    id: UUID
    organization_id: UUID
    title: str
    description: str | None = None
    event_type: EventType
    game: Game | None = None
    starts_at_utc: datetime
    ends_at_utc: datetime
    timezone: str
    status: EventStatus
    created_by_membership_id: UUID
    created_at: datetime
    updated_at: datetime
    participants: list[OrganizationEventParticipantResponse] = Field(default_factory=list)
    conflicts: list[EventConflictSummary] = Field(default_factory=list)


class OrganizationEventListResponse(BaseModel):
    items: list[OrganizationEventResponse]
    total: int
    page: int
    page_size: int


class OrganizationEventResponseUpdate(BaseModel):
    response: ParticipantDecision


class MemberAvailabilityCreate(BaseModel):
    starts_at: datetime
    ends_at: datetime
    timezone: str = Field(min_length=1, max_length=80)
    kind: AvailabilityKind
    note: str | None = Field(default=None, max_length=500)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_aware(cls, value: datetime) -> datetime:
        return _normalize_aware(value)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return validate_iana_timezone(value)

    @field_validator("note")
    @classmethod
    def normalize_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_interval(self) -> "MemberAvailabilityCreate":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        return self


class MemberAvailabilityResponse(BaseModel):
    id: UUID
    organization_id: UUID
    membership_id: UUID
    starts_at_utc: datetime
    ends_at_utc: datetime
    timezone: str
    kind: AvailabilityKind
    note: str | None = None
    created_at: datetime
    updated_at: datetime


# US-16: private VOD review and timestamped feedback.


class VODReviewStatus(str, Enum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    COMPLETED = "completed"


class VODCommentTag(str, Enum):
    MECHANICS = "mechanics"
    DECISION_MAKING = "decision_making"
    POSITIONING = "positioning"
    COMMUNICATION = "communication"
    OBJECTIVE_PLAY = "objective_play"
    OTHER = "other"


class VODReviewCreate(BaseModel):
    subject_membership_id: UUID
    game: Game
    video_url: str = Field(min_length=1, max_length=2048)
    title: str | None = Field(default=None, max_length=160)
    duration_ms: int | None = Field(default=None, ge=0)

    @field_validator("video_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return validate_vod_url(value)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class VODReviewUpdate(BaseModel):
    video_url: str | None = Field(default=None, min_length=1, max_length=2048)
    title: str | None = Field(default=None, max_length=160)
    duration_ms: int | None = Field(default=None, ge=0)
    status: VODReviewStatus | None = None

    @field_validator("video_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_vod_url(value)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_update(self) -> "VODReviewUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one review field must be provided.")
        if "video_url" in self.model_fields_set and self.video_url is None:
            raise ValueError("video_url cannot be null.")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status cannot be null.")
        return self


class VODCommentCreate(BaseModel):
    timestamp_ms: int = Field(ge=0)
    tag: VODCommentTag
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def normalize_body(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Comment body is required.")
        if len(cleaned) > 2000:
            raise ValueError("Comment body must be at most 2000 characters.")
        return cleaned


class VODCommentUpdate(BaseModel):
    timestamp_ms: int | None = Field(default=None, ge=0)
    tag: VODCommentTag | None = None
    body: str | None = Field(default=None, min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def normalize_body(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Comment body is required.")
        if len(cleaned) > 2000:
            raise ValueError("Comment body must be at most 2000 characters.")
        return cleaned

    @model_validator(mode="after")
    def validate_update(self) -> "VODCommentUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one comment field must be provided.")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Comment fields cannot be null.")
        return self


class VODCommentResponse(BaseModel):
    id: UUID
    review_id: UUID
    created_by_membership_id: UUID
    created_by_display_name: str | None = None
    timestamp_ms: int
    tag: VODCommentTag
    body: str
    created_at: datetime
    updated_at: datetime


class VODReviewResponse(BaseModel):
    id: UUID
    organization_id: UUID
    subject_membership_id: UUID
    subject_display_name: str | None = None
    created_by_membership_id: UUID
    created_by_display_name: str | None = None
    game: Game
    video_url: str
    title: str | None = None
    duration_ms: int | None = None
    status: VODReviewStatus
    created_at: datetime
    updated_at: datetime


class VODReviewDetailResponse(VODReviewResponse):
    comments: list[VODCommentResponse] = Field(default_factory=list)


class VODReviewListResponse(BaseModel):
    items: list[VODReviewResponse]
    total: int
    page: int
    page_size: int
