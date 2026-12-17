from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx
from sqlalchemy.orm import Session

from app.core.config import RIOT_API_KEY, RIOT_API_USER_AGENT
from app.providers.base import (
    GAME_VALORANT,
    GameProvider,
    NormalizedCharacterStats,
    NormalizedMatch,
    PlayerProfile,
    ProviderAuthorizationError,
    ProviderBlockedError,
    ProviderNotFoundError,
    ProviderUnavailableError,
)
from app.providers.cache import get_cached, make_cache_key, set_cached

ACCOUNT_REGIONS = {
    "eu": "europe",
    "euw": "europe",
    "eune": "europe",
    "na": "americas",
    "br": "americas",
    "latam": "americas",
    "ap": "asia",
    "kr": "asia",
}
VALID_PLATFORM_REGIONS = {"eu", "na", "br", "latam", "ap", "kr"}
PROFILE_TTL_SECONDS = 6 * 60 * 60
MATCHES_TTL_SECONDS = 10 * 60
CONTENT_TTL_SECONDS = 24 * 60 * 60


class RiotApiClient:
    """Small server-side Riot Web API client. Never exposes the API key to callers."""

    def __init__(
        self,
        api_key: str,
        *,
        user_agent: str = RIOT_API_USER_AGENT,
        client: httpx.AsyncClient | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        min_interval_seconds: float = 0.05,
    ) -> None:
        self._api_key = api_key
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            headers={
                "X-Riot-Token": api_key,
                "User-Agent": user_agent,
                "Accept": "application/json",
            },
            timeout=20.0,
            follow_redirects=True,
            transport=transport,
        )
        self._min_interval = min_interval_seconds
        self._lock = asyncio.Lock()
        self._last_request = 0.0

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        authenticated: bool = True,
        timeout: float | None = None,
    ) -> Any:
        if authenticated and not self._api_key:
            raise ProviderUnavailableError("Riot API is not configured. Set RIOT_API_KEY on the API server.")

        async with self._lock:
            delay = self._min_interval - (time.monotonic() - self._last_request)
            if delay > 0:
                await asyncio.sleep(delay)
            self._last_request = time.monotonic()

        try:
            request = self._client.build_request(
                "GET",
                url,
                params=params,
                timeout=timeout if timeout is not None else httpx.USE_CLIENT_DEFAULT,
            )
            if not authenticated:
                # Public metadata hosts (e.g. Data Dragon) must never receive the Riot API key.
                request.headers.pop("X-Riot-Token", None)
            response = await self._client.send(request)
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError("Could not reach Riot Games API.") from exc

        if response.status_code == 404:
            raise ProviderNotFoundError("Riot Games API resource was not found.")
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "")
            suffix = f" Retry after {retry_after} seconds." if retry_after.isdigit() else ""
            raise ProviderBlockedError(f"Riot Games API rate limit reached.{suffix}")
        if response.status_code in (401, 403):
            raise ProviderAuthorizationError(
                f"Riot Games API returned HTTP {response.status_code}; this key or product is not approved for this endpoint."
            )
        if response.status_code >= 500:
            raise ProviderUnavailableError(f"Riot Games API returned HTTP {response.status_code}.")
        if response.status_code >= 400:
            raise ProviderUnavailableError(f"Riot Games API rejected the request with HTTP {response.status_code}.")
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderUnavailableError("Riot Games API returned invalid JSON.") from exc


def _account_region(region: str) -> str:
    try:
        return ACCOUNT_REGIONS[region.strip().lower()]
    except KeyError as exc:
        raise ProviderUnavailableError("Unsupported Riot account region.") from exc


def _platform_region(region: str) -> str:
    normalized = region.strip().lower()
    if normalized not in VALID_PLATFORM_REGIONS:
        raise ProviderUnavailableError("Unsupported Valorant platform region.")
    return normalized


def _route(route: str) -> str:
    return f"https://{route}.api.riotgames.com"


def _content_name_map(entries: Any, id_field: str) -> dict[str, str]:
    if not isinstance(entries, list):
        return {}
    result: dict[str, str] = {}
    for item in entries:
        if not isinstance(item, dict):
            continue
        identifier = item.get(id_field) or item.get("id")
        name = item.get("name") or item.get("localizedName")
        if identifier and name:
            result[str(identifier).upper()] = str(name)
    return result


def _active_season_id(contents: dict[str, Any]) -> str | None:
    acts = contents.get("acts")
    if not isinstance(acts, list):
        return None
    for act in acts:
        if isinstance(act, dict) and act.get("isActive") and act.get("id"):
            return str(act["id"])
    for act in acts:
        if isinstance(act, dict) and str(act.get("type", "")).lower() in {"act", "episode"} and act.get("id"):
            return str(act["id"])
    return None


class RiotValorantProvider(GameProvider):
    """Official Riot Account-V1, VAL-MATCH-V1 and VAL-CONTENT-V1 adapter.

    Match history requires a Production API key and Riot Sign On approval/opt-in.
    A standard development key can resolve Riot IDs but is expected to receive
    403 from VAL-MATCH-V1. This provider never falls back to scraping.
    """

    game = GAME_VALORANT
    provider_name = "riot"

    def __init__(
        self,
        client: RiotApiClient | None = None,
        *,
        api_key: str | None = None,
    ) -> None:
        self._owns_client = client is None
        self.client = client or RiotApiClient(RIOT_API_KEY if api_key is None else api_key)

    async def aclose(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    def _account_url(self, game_name: str, tag_line: str, region: str) -> str:
        account_route = _account_region(region)
        return (
            f"{_route(account_route)}/riot/account/v1/accounts/by-riot-id/"
            f"{quote(game_name, safe='')}/{quote(tag_line, safe='')}"
        )

    def _content_url(self, region: str) -> str:
        return f"{_route(_platform_region(region))}/val/content/v1/contents"

    async def _fetch_content(
        self,
        region: str,
        *,
        db: Session | None,
        use_cache: bool,
    ) -> dict[str, Any]:
        cache_key = make_cache_key(self.provider_name, self.game, "content", {"region": region})
        if use_cache:
            cached = get_cached(db, cache_key)
            if isinstance(cached, dict):
                return cached
        url = self._content_url(region)
        payload = await self.client.get_json(url, params={"locale": "en-US"})
        if not isinstance(payload, dict):
            raise ProviderUnavailableError("Unexpected Riot content response shape.")
        if use_cache:
            set_cached(
                db,
                cache_key=cache_key,
                game=self.game,
                provider=self.provider_name,
                url=url,
                payload=payload,
                ttl_seconds=CONTENT_TTL_SECONDS,
            )
        return payload

    async def fetch_profile(
        self,
        game_name: str,
        tag_line: str,
        *,
        db: Session | None = None,
        region: str = "eu",
        platform: str = "pc",
        use_cache: bool = True,
        **kwargs: Any,
    ) -> PlayerProfile:
        normalized_region = _platform_region(region)
        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "profile",
            {"game_name": game_name.lower(), "tag_line": tag_line.lower(), "region": normalized_region},
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if cached is not None:
                return PlayerProfile.model_validate(cached)

        url = self._account_url(game_name, tag_line, normalized_region)
        account = await self.client.get_json(url)
        if not isinstance(account, dict) or not account.get("puuid"):
            raise ProviderUnavailableError("Riot Account-V1 returned an unexpected account response.")
        contents = await self._fetch_content(normalized_region, db=db, use_cache=use_cache)
        character_names = _content_name_map(contents.get("characters"), "id")
        map_names = _content_name_map(contents.get("maps"), "id")
        profile = PlayerProfile(
            game=self.game,
            provider=self.provider_name,
            game_name=str(account.get("gameName") or game_name),
            tag_line=str(account.get("tagLine") or tag_line),
            region=normalized_region,
            platform=platform,
            external_id=str(account["puuid"]),
            season_id=_active_season_id(contents),
            source_url=url,
            character_names=character_names,
            map_names=map_names,
            metadata={"routing_region": _account_region(normalized_region)},
        )
        if use_cache:
            set_cached(
                db,
                cache_key=cache_key,
                game=self.game,
                provider=self.provider_name,
                url=url,
                payload=profile.model_dump(mode="json"),
                ttl_seconds=PROFILE_TTL_SECONDS,
            )
        return profile

    async def fetch_matches(
        self,
        game_name: str,
        tag_line: str,
        *,
        queue: str = "competitive",
        limit: int = 20,
        character_names: dict[str, str] | None = None,
        map_names: dict[str, str] | None = None,
        db: Session | None = None,
        use_cache: bool = True,
        region: str = "eu",
        platform: str = "pc",
        **kwargs: Any,
    ) -> list[NormalizedMatch]:
        normalized_region = _platform_region(region)
        if platform.strip().lower() != "pc":
            raise ProviderUnavailableError("Riot console match-history endpoints are not implemented yet.")
        profile = None
        if not character_names or map_names is None:
            profile = await self.fetch_profile(
                game_name,
                tag_line,
                db=db,
                region=normalized_region,
                platform=platform,
                use_cache=use_cache,
            )
            character_names = character_names or profile.character_names
            map_names = map_names or profile.map_names
        if profile is None:
            profile = await self.fetch_profile(
                game_name,
                tag_line,
                db=db,
                region=normalized_region,
                platform=platform,
                use_cache=use_cache,
            )

        puuid = profile.external_id
        if not puuid:
            raise ProviderUnavailableError("Riot Account-V1 did not provide the player PUUID.")
        queue_filter = queue.strip().lower()
        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "matches",
            {"puuid": puuid, "queue": queue_filter, "limit": limit, "region": normalized_region},
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if isinstance(cached, list):
                return [NormalizedMatch.model_validate(item) for item in cached]

        matchlist_url = f"{_route(normalized_region)}/val/match/v1/matchlists/by-puuid/{quote(puuid, safe='')}"
        params = {"queue": queue_filter} if queue_filter and queue_filter != "all" else None
        matchlist = await self.client.get_json(matchlist_url, params=params)
        history = matchlist.get("history") if isinstance(matchlist, dict) else None
        if not isinstance(history, list):
            raise ProviderUnavailableError("Riot VAL-MATCH-V1 returned an unexpected matchlist response.")

        matches: list[NormalizedMatch] = []
        for item in history[: max(1, min(limit, 100))]:
            if not isinstance(item, dict) or not item.get("matchId"):
                continue
            match_id = str(item["matchId"])
            match_url = f"{_route(normalized_region)}/val/match/v1/matches/{quote(match_id, safe='')}"
            raw = await self.client.get_json(match_url)
            if not isinstance(raw, dict):
                raise ProviderUnavailableError("Riot VAL-MATCH-V1 returned an unexpected match response.")
            match = self._normalize_match(
                raw,
                puuid=puuid,
                queue_fallback=queue_filter,
                map_names=map_names or {},
                character_names=character_names or {},
                source_url=match_url,
            )
            if match is not None:
                matches.append(match)

        if use_cache:
            set_cached(
                db,
                cache_key=cache_key,
                game=self.game,
                provider=self.provider_name,
                url=matchlist_url,
                payload=[item.model_dump(mode="json") for item in matches],
                ttl_seconds=MATCHES_TTL_SECONDS,
            )
        return matches

    @staticmethod
    def _normalize_match(
        raw: dict[str, Any],
        *,
        puuid: str,
        queue_fallback: str,
        map_names: dict[str, str],
        character_names: dict[str, str],
        source_url: str,
    ) -> NormalizedMatch | None:
        info = raw.get("matchInfo")
        players = raw.get("players")
        if not isinstance(info, dict) or not isinstance(players, list):
            raise ProviderUnavailableError("Riot VAL-MATCH-V1 match is missing match info or players.")
        player = next(
            (entry for entry in players if isinstance(entry, dict) and entry.get("puuid") == puuid),
            None,
        )
        if player is None:
            return None
        stats = player.get("stats") if isinstance(player.get("stats"), dict) else {}
        team_id = str(player.get("teamId") or "")
        teams = raw.get("teams") if isinstance(raw.get("teams"), list) else []
        team = next(
            (entry for entry in teams if isinstance(entry, dict) and str(entry.get("teamId")) == team_id),
            None,
        )
        if isinstance(team, dict) and team.get("won") is True:
            result = "win"
        elif isinstance(team, dict) and team.get("won") is False:
            result = "loss"
        else:
            result = "draw"

        game_start = info.get("gameStartMillis")
        if not isinstance(game_start, (int, float)):
            raise ProviderUnavailableError("Riot VAL-MATCH-V1 match has no game start timestamp.")
        played_at = datetime.fromtimestamp(game_start / 1000, tz=timezone.utc)
        character_id = str(player.get("characterId") or "")
        map_id = str(info.get("mapId") or "") or None
        rounds = int(info.get("roundsPlayed") or (team.get("roundsPlayed") if isinstance(team, dict) else 0) or 0)
        score = float(stats.get("score") or 0)
        shots = stats.get("shots") if isinstance(stats.get("shots"), dict) else {}
        return NormalizedMatch(
            game=GAME_VALORANT,
            provider="riot",
            external_id=str(info.get("matchId") or raw.get("matchId") or ""),
            player_ref=puuid,
            queue=str(info.get("queueId") or queue_fallback or "all").lower(),
            map_id=map_id,
            map_name=map_names.get(map_id.upper(), map_id) if map_id else None,
            patch=str(info.get("gameVersion") or "") or None,
            played_at=played_at,
            duration_ms=info.get("gameLengthMillis"),
            character_id=character_id or None,
            character=character_names.get(character_id.upper(), character_id or "Unknown"),
            team_id=team_id or None,
            result=result,
            kills=int(stats.get("kills") or 0),
            deaths=int(stats.get("deaths") or 0),
            assists=int(stats.get("assists") or 0),
            rounds=rounds,
            won_rounds=int(team.get("roundsWon") or 0) if isinstance(team, dict) else 0,
            acs=round(score / rounds, 2) if rounds else 0.0,
            score=score,
            headshots=int(shots.get("headshots") or 0),
            bodyshots=int(shots.get("bodyshots") or 0),
            legshots=int(shots.get("legshots") or 0),
            raw=raw,
            source_url=source_url,
            players=players,
        )

    async def fetch_agent_or_champion_stats(
        self,
        game_name: str,
        tag_line: str,
        *,
        queue: str = "competitive",
        season_id: str | None = None,
        db: Session | None = None,
        use_cache: bool = True,
        **kwargs: Any,
    ) -> list[NormalizedCharacterStats]:
        matches = await self.fetch_matches(
            game_name,
            tag_line,
            queue=queue,
            limit=int(kwargs.get("limit", 100)),
            db=db,
            use_cache=use_cache,
            region=str(kwargs.get("region", "eu")),
            platform=str(kwargs.get("platform", "pc")),
        )
        grouped: dict[str, list[NormalizedMatch]] = {}
        for match in matches:
            grouped.setdefault(match.character_id or match.character, []).append(match)

        aggregates: list[NormalizedCharacterStats] = []
        for character_id, character_matches in grouped.items():
            rounds = sum(match.rounds for match in character_matches)
            aggregates.append(
                NormalizedCharacterStats(
                    game=self.game,
                    provider=self.provider_name,
                    character_id=character_id,
                    character=character_matches[0].character,
                    games=len(character_matches),
                    wins=sum(match.result == "win" for match in character_matches),
                    losses=sum(match.result == "loss" for match in character_matches),
                    draws=sum(match.result == "draw" for match in character_matches),
                    rounds=rounds,
                    kills=sum(match.kills for match in character_matches),
                    deaths=sum(match.deaths for match in character_matches),
                    assists=sum(match.assists for match in character_matches),
                    acs=(sum(match.score for match in character_matches) / rounds) if rounds else 0,
                    damage=sum(match.damage for match in character_matches),
                    headshots=sum(match.headshots for match in character_matches),
                    bodyshots=sum(match.bodyshots for match in character_matches),
                    legshots=sum(match.legshots for match in character_matches),
                    score=int(sum(match.score for match in character_matches)),
                )
            )
        return aggregates
