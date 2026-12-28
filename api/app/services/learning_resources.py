from __future__ import annotations

from html import unescape
from typing import Any, Literal

import httpx
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import YOUTUBE_API_KEY
from app.providers.base import (
    ProviderAuthorizationError,
    ProviderBlockedError,
    ProviderNotFoundError,
    ProviderUnavailableError,
)
from app.providers.cache import get_cached, make_cache_key, set_cached
from app.services.weakness import (
    WeaknessFocusArea,
    build_weakness_response,
)

Game = Literal["league", "valorant"]

APPROVED_YOUTUBE_CHANNELS: dict[Game, tuple[str, ...]] = {
    "valorant": (
        "@OD26",
        "@OD26Coaching",
        "@Woohoojin",
        "@trickvalcoach",
        "@CoachKonpeki",
        "@skillcappedvalorant",
    ),
    "league": ("@skillcapped", "@AloisNL", "@CoachCurtis", "@Virkayu"),
}

CATEGORY_SEARCH_TERMS: dict[Game, dict[str, str]] = {
    "valorant": {
        "mechanics": "aim gunfights crosshair placement",
        "macro": "attack defense round strategy utility",
        "game_sense": "positioning timing decision making",
        "consistency": "mental reset practice routine consistency",
    },
    "league": {
        "combat": "trading skirmishes teamfighting",
        "farming": "last hitting wave management csing",
        "vision": "warding tracking map awareness",
        "consistency": "death reduction consistency decision making",
        "impact": "objectives macro win conversion",
    },
}

METRIC_SEARCH_TERMS: dict[Game, dict[str, str]] = {
    "valorant": {
        "headshot_pct": "headshot accuracy aim training crosshair placement",
        "acs": "average combat score damage per round",
        "kd_ratio": "kill death ratio winning duels trading",
        "win_rate": "round win conversion attack defense",
        "kast_pct": "kills assists survived traded rounds",
        "damage_per_round": "damage per round ADR trading",
        "kill_participation": "team fight impact kill participation",
        "first_kill_death_ratio": "opening duels first contact positioning",
        "first_kill_share": "entry fragging opening kills",
        "acs_stddev": "consistent ACS stable performance",
        "kda_stddev": "consistent KDA decision making",
    },
    "league": {
        "damage_per_min": "damage per minute team fighting trading",
        "kda": "kills deaths assists teamfight positioning",
        "kill_participation": "kill participation rotations skirmishes",
        "cs_per_min": "last hitting CS per minute minion wave control",
        "gold_per_min": "gold income efficiency recall timings",
        "vision_score_per_min": "warding vision control map awareness",
        "vision_score": "ward placement vision denial control wards",
        "damage_per_min_stddev": "consistent damage positioning",
        "deaths_per_game": "reduce deaths map awareness safe positioning",
        "kda_stddev": "consistent KDA safer fights",
        "win_rate": "win conversion objectives macro",
        "damage_share": "team damage share teamfight positioning",
    },
}

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
SEARCH_CACHE_SECONDS = 24 * 60 * 60
CHANNEL_CACHE_SECONDS = 30 * 24 * 60 * 60


class LearningVideo(BaseModel):
    video_id: str
    title: str
    description: str
    channel_title: str
    channel_handle: str
    url: str
    thumbnail_url: str | None = None
    published_at: str | None = None


class LearningResourceArea(BaseModel):
    key: str
    label: str
    score: float
    videos: list[LearningVideo]


class LearningResourcesResponse(BaseModel):
    account_id: str
    game: Game
    scope: str
    status: Literal["ready", "insufficient_data", "partial"]
    focus_areas: list[LearningResourceArea]
    message: str | None = None


class YouTubeLearningResourcesProvider:
    def __init__(
        self,
        api_key: str = YOUTUBE_API_KEY,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._client = httpx.AsyncClient(timeout=10.0, transport=transport)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def resolve_channel_id(self, db: Session, game: Game, handle: str) -> str:
        cache_key = make_cache_key("youtube", game, "channel", {"handle": handle.lower()})
        cached = get_cached(db, cache_key)
        if isinstance(cached, dict) and isinstance(cached.get("channel_id"), str):
            return cached["channel_id"]

        payload = await self._request_json(
            f"{YOUTUBE_API_BASE}/channels",
            {
                "part": "id",
                "forHandle": handle.removeprefix("@"),
            },
        )
        items = payload.get("items")
        if not isinstance(items, list):
            raise ProviderUnavailableError("YouTube returned an invalid channel response.")
        if not items:
            raise ProviderNotFoundError(f"Approved YouTube channel {handle} could not be resolved.")
        first_item = items[0]
        channel_id = first_item.get("id") if isinstance(first_item, dict) else None
        if not isinstance(channel_id, str) or not channel_id:
            raise ProviderUnavailableError("YouTube returned an invalid channel response.")

        set_cached(
            db,
            cache_key=cache_key,
            game=game,
            provider="youtube",
            url=f"{YOUTUBE_API_BASE}/channels",
            payload={"channel_id": channel_id},
            ttl_seconds=CHANNEL_CACHE_SECONDS,
        )
        return channel_id

    async def search_videos(
        self,
        db: Session,
        *,
        game: Game,
        channel_id: str,
        query: str,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "channelId": channel_id,
            "maxResults": 50,
            "order": "relevance",
            "part": "snippet",
            "q": query,
            "relevanceLanguage": "en",
            "safeSearch": "moderate",
            "type": "video",
        }
        cache_key = make_cache_key("youtube", game, "search", params)
        cached = get_cached(db, cache_key)
        if isinstance(cached, dict):
            return cached

        payload = await self._request_json(f"{YOUTUBE_API_BASE}/search", params)
        set_cached(
            db,
            cache_key=cache_key,
            game=game,
            provider="youtube",
            url=f"{YOUTUBE_API_BASE}/search",
            payload=payload,
            ttl_seconds=SEARCH_CACHE_SECONDS,
        )
        return payload

    async def _request_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderAuthorizationError(
                "Set the server-side YOUTUBE_API_KEY to enable learning resources."
            )

        try:
            response = await self._client.get(url, params={**params, "key": self._api_key})
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError("YouTube Data API request failed.") from exc

        if response.status_code == 429:
            raise ProviderBlockedError("YouTube Data API rate limit was reached.")
        if response.status_code in (401, 403):
            reason = _youtube_error_reason(response)
            if reason in {"quotaExceeded", "dailyLimitExceeded", "userRateLimitExceeded"}:
                raise ProviderBlockedError("YouTube Data API quota was reached.")
            raise ProviderAuthorizationError(
                "YouTube Data API access was denied. Check the server-side key and API configuration."
            )
        if response.status_code >= 500:
            raise ProviderUnavailableError("YouTube Data API is temporarily unavailable.")
        if response.status_code >= 400:
            raise ProviderUnavailableError(
                f"YouTube Data API returned HTTP {response.status_code}."
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderUnavailableError("YouTube Data API returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise ProviderUnavailableError("YouTube Data API returned an invalid response.")
        return payload


async def get_learning_resources(
    db: Session,
    provider: YouTubeLearningResourcesProvider,
    *,
    account_id: str,
    game: Game,
    scope: str,
    categories: object,
) -> LearningResourcesResponse:
    weaknesses = build_weakness_response(
        account_id=account_id,
        game=game,
        scope=scope,
        categories=categories,
    )
    if weaknesses.status != "ready":
        return LearningResourcesResponse(
            account_id=account_id,
            game=game,
            scope=scope,
            status="insufficient_data",
            focus_areas=[],
            message=weaknesses.message,
        )

    resource_areas: list[LearningResourceArea] = []
    for area in weaknesses.focus_areas:
        videos = await _videos_for_area(db, provider, game, area)
        resource_areas.append(
            LearningResourceArea(
                key=area.key,
                label=area.label,
                score=area.score,
                videos=videos,
            )
        )

    complete = all(len(area.videos) >= 3 for area in resource_areas)
    return LearningResourcesResponse(
        account_id=account_id,
        game=game,
        scope=scope,
        status="ready" if complete else "partial",
        focus_areas=resource_areas,
        message=(
            None
            if complete
            else (
                "Category and weakest-metric searches still found fewer than three relevant videos "
                "for one or more areas in the approved channels."
            )
        ),
    )


async def _videos_for_area(
    db: Session,
    provider: YouTubeLearningResourcesProvider,
    game: Game,
    area: WeaknessFocusArea,
) -> list[LearningVideo]:
    videos: list[LearningVideo] = []
    seen_ids: set[str] = set()

    for query in _search_queries(game, area):
        for handle in APPROVED_YOUTUBE_CHANNELS[game]:
            channel_id = await provider.resolve_channel_id(db, game, handle)
            response = await provider.search_videos(
                db,
                game=game,
                channel_id=channel_id,
                query=query,
            )
            items = response.get("items")
            if not isinstance(items, list):
                raise ProviderUnavailableError("YouTube returned an invalid video-search response.")
            for item in items:
                video = _learning_video(item, channel_id=channel_id, handle=handle)
                if video is None or video.video_id in seen_ids:
                    continue
                seen_ids.add(video.video_id)
                videos.append(video)
                if len(videos) == 3:
                    return videos
    return videos


def _search_queries(game: Game, area: WeaknessFocusArea) -> list[str]:
    game_label = "League of Legends" if game == "league" else "VALORANT"
    area_label = unescape(area.label)
    category_terms = unescape(CATEGORY_SEARCH_TERMS[game].get(area.key, area_label))
    queries = [f"{game_label} {category_terms} coaching guide"]
    weakest_metrics = sorted(area.metrics, key=lambda metric: (metric.percentile, metric.key))

    for metric in weakest_metrics:
        metric_terms = unescape(METRIC_SEARCH_TERMS[game].get(metric.key, metric.label))
        query = f"{game_label} {metric_terms} coaching tutorial"
        if query not in queries:
            queries.append(query)
        if len(queries) == 3:
            break
    return queries


def _learning_video(
    item: Any,
    *,
    channel_id: str,
    handle: str,
) -> LearningVideo | None:
    if not isinstance(item, dict):
        return None
    identifier = item.get("id")
    snippet = item.get("snippet")
    if not isinstance(identifier, dict) or not isinstance(snippet, dict):
        return None
    video_id = identifier.get("videoId")
    returned_channel_id = snippet.get("channelId")
    title = snippet.get("title")
    if (
        not isinstance(video_id, str)
        or not video_id
        or returned_channel_id != channel_id
        or not isinstance(title, str)
        or not title
    ):
        return None

    thumbnails = snippet.get("thumbnails")
    thumbnail_url = None
    if isinstance(thumbnails, dict):
        for size in ("medium", "high", "default"):
            thumbnail = thumbnails.get(size)
            if isinstance(thumbnail, dict) and isinstance(thumbnail.get("url"), str):
                thumbnail_url = thumbnail["url"]
                break

    return LearningVideo(
        video_id=video_id,
        title=unescape(title),
        description=unescape(snippet.get("description", ""))
        if isinstance(snippet.get("description"), str)
        else "",
        channel_title=unescape(snippet.get("channelTitle", handle))
        if isinstance(snippet.get("channelTitle"), str)
        else handle,
        channel_handle=handle,
        url=f"https://www.youtube.com/watch?v={video_id}",
        thumbnail_url=thumbnail_url,
        published_at=snippet.get("publishedAt")
        if isinstance(snippet.get("publishedAt"), str)
        else None,
    )


def _youtube_error_reason(response: httpx.Response) -> str | None:
    try:
        payload = response.json()
    except ValueError:
        return None
    error = payload.get("error") if isinstance(payload, dict) else None
    errors = error.get("errors") if isinstance(error, dict) else None
    if not isinstance(errors, list) or not errors or not isinstance(errors[0], dict):
        return None
    reason = errors[0].get("reason")
    return reason if isinstance(reason, str) else None
