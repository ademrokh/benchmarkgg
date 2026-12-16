from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProviderCache


def make_cache_key(provider: str, game: str, endpoint: str, params: dict[str, Any]) -> str:
    canonical = json.dumps(params, sort_keys=True, default=str, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
    return f"{provider}:{game}:{endpoint}:{digest}"[:512]


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def get_cached(db: Session | None, cache_key: str, now: datetime | None = None) -> Any | None:
    if db is None:
        return None
    current = now or datetime.now(timezone.utc)
    row = db.scalar(select(ProviderCache).where(ProviderCache.cache_key == cache_key))
    if row is None or as_utc(row.expires_at) <= current:
        return None
    return row.payload


def set_cached(
    db: Session | None,
    *,
    cache_key: str,
    game: str,
    provider: str,
    url: str,
    payload: Any,
    ttl_seconds: int,
    status_code: int = 200,
    now: datetime | None = None,
) -> None:
    if db is None:
        return
    current = now or datetime.now(timezone.utc)
    expires_at = current + timedelta(seconds=ttl_seconds)
    row = db.scalar(select(ProviderCache).where(ProviderCache.cache_key == cache_key))
    if row is None:
        row = ProviderCache(
            cache_key=cache_key,
            game=game,
            provider=provider,
            url=url,
            payload=payload,
            status_code=status_code,
            fetched_at=current,
            expires_at=expires_at,
        )
        db.add(row)
    else:
        row.url = url
        row.payload = payload
        row.status_code = status_code
        row.fetched_at = current
        row.expires_at = expires_at
    db.commit()
