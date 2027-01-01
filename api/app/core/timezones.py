from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def require_aware_utc(value: datetime, field_name: str = "datetime") -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must include a timezone offset.")
    return value.astimezone(timezone.utc)


def validate_iana_timezone(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("A valid IANA timezone is required.")
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        raise ValueError("Timezone must be a valid IANA timezone name.") from None
    return cleaned


def intervals_overlap(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> bool:
    """Half-open interval overlap: [start_a, end_a) and [start_b, end_b)."""
    return start_a < end_b and start_b < end_a


def format_in_timezone(value: datetime, timezone_name: str) -> str:
    """Format an aware UTC datetime for display in an IANA timezone."""
    aware = require_aware_utc(value)
    return aware.astimezone(ZoneInfo(validate_iana_timezone(timezone_name))).isoformat()
