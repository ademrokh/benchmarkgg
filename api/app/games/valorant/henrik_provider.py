from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.core.config import HENRIK_API_KEY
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
from app.providers.http import ProviderHttpClient, ProviderHttpConfig

BASE_URL = "https://api.henrikdev.xyz"
PROFILE_TTL_SECONDS = 6 * 60 * 60
MATCHES_TTL_SECONDS = 60 * 60
STATS_TTL_SECONDS = 60 * 60


def _as_int(value: Any, default: int = 0) -> int:
    if isinstance(value, (int, float)):
        return int(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float = 0.0) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value)
    else:
        raise ProviderUnavailableError("HenrikDev match has an invalid started_at timestamp.")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _data(payload: dict[str, Any], label: str) -> Any:
    if payload.get("status") != 200 or "data" not in payload:
        raise ProviderUnavailableError(f"HenrikDev {label} response did not contain data.")
    return payload["data"]


def _rounds_for_team(match: dict[str, Any], team_id: str) -> tuple[int, int]:
    for team in match.get("teams", []):
        if isinstance(team, dict) and str(team.get("team_id")) == team_id:
            rounds = team.get("rounds") or {}
            if isinstance(rounds, dict):
                won = _as_int(rounds.get("won"))
                lost = _as_int(rounds.get("lost"))
                return won, lost
    return 0, 0


def _normalize_match(
    raw: dict[str, Any],
    *,
    player_puuid: str,
    requested_queue: str,
    source_url: str,
) -> NormalizedMatch:
    metadata = raw.get("metadata") or {}
    players = raw.get("players") or []
    if not isinstance(metadata, dict) or not isinstance(players, list):
        raise ProviderUnavailableError("HenrikDev match response has an unexpected shape.")

    match_id = str(metadata.get("match_id") or "")
    if not match_id:
        raise ProviderUnavailableError("HenrikDev match response is missing match_id.")

    player = next(
        (
            item
            for item in players
            if isinstance(item, dict) and item.get("puuid") == player_puuid
        ),
        None,
    )
    if player is None:
        raise ProviderUnavailableError("HenrikDev match response did not include a player.")

    puuid = str(player.get("puuid") or "")
    team_id = str(player.get("team_id") or "")
    teams = raw.get("teams") or []
    team = next(
        (
            item
            for item in teams
            if isinstance(item, dict) and str(item.get("team_id")) == team_id
        ),
        {},
    )
    won_rounds, lost_rounds = _rounds_for_team(raw, team_id)
    rounds = won_rounds + lost_rounds
    if not rounds:
        rounds = _as_int(metadata.get("rounds_played"))

    stats = player.get("stats") or {}
    damage = stats.get("damage") or {}
    agent = player.get("agent") or {}
    map_data = metadata.get("map") or {}
    queue_data = metadata.get("queue") or {}
    if not isinstance(stats, dict) or not isinstance(damage, dict):
        raise ProviderUnavailableError("HenrikDev match response has invalid player stats.")

    round_data = raw.get("rounds") or []
    known_rounds: set[int] = set()
    first_kills = 0
    first_deaths = 0
    plantings = 0
    defusings = 0
    aces = 0
    kast_rounds = 0
    kill_events = raw.get("kills") or []
    if not isinstance(round_data, list):
        round_data = []
    if not isinstance(kill_events, list):
        kill_events = []

    killed_rounds: set[int] = set()
    assisted_rounds: set[int] = set()
    died_rounds: set[int] = set()
    first_event_rounds: set[int] = set()
    for event in kill_events:
        if not isinstance(event, dict):
            continue
        round_number = _as_int(event.get("round"))
        killer = event.get("killer") or {}
        victim = event.get("victim") or {}
        assistants = event.get("assistants") or []
        if isinstance(killer, dict) and killer.get("puuid") == puuid:
            killed_rounds.add(round_number)
        if isinstance(victim, dict) and victim.get("puuid") == puuid:
            died_rounds.add(round_number)
        if isinstance(assistants, list) and any(
            isinstance(item, dict) and item.get("puuid") == puuid
            for item in assistants
        ):
            assisted_rounds.add(round_number)
        if round_number not in first_event_rounds:
            first_event_rounds.add(round_number)
            if isinstance(victim, dict) and victim.get("puuid") == puuid:
                first_deaths += 1

    for round_item in round_data:
        if not isinstance(round_item, dict):
            continue
        round_number = _as_int(round_item.get("id"))
        if round_number:
            known_rounds.add(round_number)
        first_blood = round_item.get("first_blood") or {}
        if isinstance(first_blood, dict) and first_blood.get("puuid") == puuid:
            first_kills += 1
        plant = round_item.get("plant") or {}
        if isinstance(plant, dict):
            planter = plant.get("player") or {}
            if isinstance(planter, dict) and planter.get("puuid") == puuid:
                plantings += 1
        defuse = round_item.get("defuse") or {}
        if isinstance(defuse, dict):
            defuser = defuse.get("player") or {}
            if isinstance(defuser, dict) and defuser.get("puuid") == puuid:
                defusings += 1
        round_stats = round_item.get("stats") or []
        if isinstance(round_stats, list):
            for item in round_stats:
                if not isinstance(item, dict):
                    continue
                round_player = item.get("player") or {}
                if (
                    not isinstance(round_player, dict)
                    or round_player.get("puuid") != puuid
                ):
                    continue
                item_stats = item.get("stats") or {}
                if isinstance(item_stats, dict) and _as_int(item_stats.get("kills")) >= 5:
                    aces += 1

    for round_number in known_rounds:
        if round_number in killed_rounds or round_number in assisted_rounds or round_number not in died_rounds:
            kast_rounds += 1

    team_kills = sum(
        _as_int((item.get("stats") or {}).get("kills"))
        for item in players
        if isinstance(item, dict) and str(item.get("team_id")) == team_id
    )
    score = _as_int(stats.get("score"))
    result = "win" if team.get("won") is True else "loss"
    queue_id = str(queue_data.get("id") or requested_queue)
    character_id = str(agent.get("id") or "") or None
    character = str(agent.get("name") or character_id or "Unknown")
    performance = player.get("performance") or {}
    performance_score = (
        _as_float(performance.get("score")) if isinstance(performance, dict) else None
    )

    return NormalizedMatch(
        game=GAME_VALORANT,
        provider="henrik",
        external_id=match_id,
        player_ref=puuid,
        queue=queue_id,
        map_id=str(map_data.get("id") or "") or None,
        map_name=str(map_data.get("name") or "") or None,
        patch=str(metadata.get("game_version") or "") or None,
        played_at=_parse_datetime(metadata.get("started_at")),
        duration_ms=_as_int(metadata.get("game_length_in_ms")) or None,
        character_id=character_id,
        character=character,
        team_id=team_id or None,
        result=result,
        kills=_as_int(stats.get("kills")),
        deaths=_as_int(stats.get("deaths")),
        assists=_as_int(stats.get("assists")),
        rounds=rounds,
        won_rounds=won_rounds,
        acs=round(score / rounds, 2) if rounds else 0.0,
        score=score,
        damage=_as_float(damage.get("dealt")),
        damage_taken=_as_float(damage.get("received")),
        headshots=_as_int(stats.get("headshots")),
        bodyshots=_as_int(stats.get("bodyshots")),
        legshots=_as_int(stats.get("legshots")),
        first_kills=first_kills,
        first_deaths=first_deaths,
        team_kills=team_kills,
        kast_rounds=kast_rounds,
        bomb_plantings=plantings,
        bomb_defusings=defusings,
        aces=aces,
        performance_score=performance_score,
        raw=raw,
        source_url=source_url,
    )


class HenrikValorantProvider(GameProvider):
    """HenrikDev public API adapter for Valorant profile and match data."""

    game = GAME_VALORANT
    provider_name = "henrik"

    def __init__(
        self,
        http: ProviderHttpClient | None = None,
        *,
        api_key: str | None = None,
    ) -> None:
        self._owns_http = http is None
        self.http = http or ProviderHttpClient(
            ProviderHttpConfig(provider="henrik-valorant", respect_robots=False)
        )
        self.api_key = api_key or HENRIK_API_KEY

    async def aclose(self) -> None:
        if self._owns_http:
            await self.http.aclose()

    async def _request_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise ProviderUnavailableError(
                "HenrikDev API is not configured. Set HENRIK_API_KEY on the API server."
            )
        try:
            response = await self.http.request(
                "GET",
                url,
                headers={"Authorization": self.api_key},
                params=params,
            )
        except ProviderBlockedError as exc:
            if "HTTP 403" in str(exc):
                raise ProviderAuthorizationError(
                    "HenrikDev API rejected the configured API key."
                ) from exc
            raise
        except ProviderUnavailableError as exc:
            if "HTTP 401" in str(exc):
                raise ProviderAuthorizationError(
                    "HenrikDev API rejected the configured API key."
                ) from exc
            raise
        try:
            payload = response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise ProviderUnavailableError("HenrikDev returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise ProviderUnavailableError("HenrikDev returned an unexpected response shape.")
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
        affinity = region.lower()
        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "profile",
            {
                "game_name": game_name.lower(),
                "tag_line": tag_line.lower(),
                "region": affinity,
                "platform": platform.lower(),
            },
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if cached is not None:
                return PlayerProfile.model_validate(cached)

        account_url = (
            f"{BASE_URL}/valorant/v1/account/{quote(game_name, safe='')}/"
            f"{quote(tag_line, safe='')}"
        )
        account_payload = _data(
            await self._request_json(account_url),
            "account",
        )
        if not isinstance(account_payload, dict) or not account_payload.get("puuid"):
            raise ProviderUnavailableError("HenrikDev account response was incomplete.")

        mmr_url = (
            f"{BASE_URL}/valorant/v3/mmr/{quote(affinity, safe='')}/"
            f"{quote(platform.lower(), safe='')}/{quote(game_name, safe='')}/"
            f"{quote(tag_line, safe='')}"
        )
        mmr_payload: dict[str, Any] = {}
        try:
            mmr_payload = _data(
                await self._request_json(mmr_url),
                "MMR",
            )
        except ProviderNotFoundError:
            pass

        current = mmr_payload.get("current") or {}
        tier = current.get("tier") or {}
        latest = mmr_payload.get("latest_update") or {}
        latest_season = latest.get("season") or {}
        season_id = str(latest_season.get("id") or "") or None
        if season_id is None:
            seasonal = mmr_payload.get("seasonal") or []
            if isinstance(seasonal, list):
                for item in seasonal:
                    if isinstance(item, dict) and item.get("season"):
                        season_id = str(item["season"].get("id") or "") or None
                        if season_id:
                            break

        profile = PlayerProfile(
            game=self.game,
            provider=self.provider_name,
            game_name=str(account_payload.get("name") or game_name),
            tag_line=str(account_payload.get("tag") or tag_line),
            region=str(account_payload.get("region") or affinity).lower(),
            platform=platform.lower(),
            external_id=str(account_payload["puuid"]),
            level=_as_int(account_payload.get("account_level")) or None,
            competitive_tier=_as_int(tier.get("id")) or None,
            rank_name=str(tier.get("name") or "") or None,
            season_id=season_id,
            queue_id="competitive",
            source_url=account_url,
            metadata={"mmr": mmr_payload},
        )
        if use_cache:
            set_cached(
                db,
                cache_key=cache_key,
                game=self.game,
                provider=self.provider_name,
                url=account_url,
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
        character_roles: dict[str, str] | None = None,
        db: Session | None = None,
        region: str = "eu",
        platform: str = "pc",
        use_cache: bool = True,
        **kwargs: Any,
    ) -> list[NormalizedMatch]:
        affinity = region.lower()
        target_limit = max(1, min(limit, 100))
        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "matches",
            {
                "game_name": game_name.lower(),
                "tag_line": tag_line.lower(),
                "region": affinity,
                "platform": platform.lower(),
                "queue": queue.lower(),
                "limit": target_limit,
            },
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if cached is not None:
                return [NormalizedMatch.model_validate(item) for item in cached]

        url = (
            f"{BASE_URL}/valorant/v4/matches/{quote(affinity, safe='')}/"
            f"{quote(platform.lower(), safe='')}/{quote(game_name, safe='')}/"
            f"{quote(tag_line, safe='')}"
        )
        profile = await self.fetch_profile(
            game_name,
            tag_line,
            db=db,
            region=affinity,
            platform=platform,
            use_cache=use_cache,
        )
        if not profile.external_id:
            raise ProviderUnavailableError("HenrikDev account response did not include a PUUID.")
        matches: list[NormalizedMatch] = []
        start = 0
        while len(matches) < target_limit:
            size = min(10, target_limit - len(matches))
            params: dict[str, Any] = {"size": size, "start": start}
            if queue.lower() != "all":
                params["queue"] = queue
            payload = _data(
                await self._request_json(url, params=params),
                "matches",
            )
            if not isinstance(payload, list):
                raise ProviderUnavailableError("HenrikDev matches response was not an array.")
            if not payload:
                break
            for item in payload:
                if not isinstance(item, dict):
                    continue
                matches.append(
                    _normalize_match(
                        item,
                        player_puuid=profile.external_id,
                        requested_queue=queue,
                        source_url=url,
                    )
                )
            if len(payload) < size:
                break
            start += len(payload)

        if use_cache:
            set_cached(
                db,
                cache_key=cache_key,
                game=self.game,
                provider=self.provider_name,
                url=url,
                payload=[item.model_dump(mode="json") for item in matches],
                ttl_seconds=MATCHES_TTL_SECONDS,
            )
        return matches

    async def fetch_agent_or_champion_stats(
        self,
        game_name: str,
        tag_line: str,
        *,
        queue: str = "competitive",
        season_id: str | None = None,
        character_names: dict[str, str] | None = None,
        character_roles: dict[str, str] | None = None,
        db: Session | None = None,
        region: str = "eu",
        platform: str = "pc",
        use_cache: bool = True,
        **kwargs: Any,
    ) -> list[NormalizedCharacterStats]:
        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "agent_stats",
            {
                "game_name": game_name.lower(),
                "tag_line": tag_line.lower(),
                "region": region.lower(),
                "platform": platform.lower(),
                "queue": queue.lower(),
            },
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if cached is not None:
                return [NormalizedCharacterStats.model_validate(item) for item in cached]

        matches = await self.fetch_matches(
            game_name,
            tag_line,
            queue=queue,
            limit=10,
            character_names=character_names or {},
            map_names={},
            character_roles=character_roles or {},
            db=db,
            region=region,
            platform=platform,
            use_cache=use_cache,
        )
        grouped: dict[str, list[NormalizedMatch]] = defaultdict(list)
        for match in matches:
            grouped[match.character_id or match.character].append(match)

        stats: list[NormalizedCharacterStats] = []
        for character_id, items in grouped.items():
            games = len(items)
            rounds = sum(item.rounds for item in items)
            score = sum(item.score for item in items)
            stats.append(
                NormalizedCharacterStats(
                    game=self.game,
                    provider=self.provider_name,
                    character_id=character_id,
                    character=items[0].character,
                    games=games,
                    wins=sum(item.result == "win" for item in items),
                    losses=sum(item.result == "loss" for item in items),
                    draws=sum(item.result == "draw" for item in items),
                    rounds=rounds,
                    kills=sum(item.kills for item in items),
                    deaths=sum(item.deaths for item in items),
                    assists=sum(item.assists for item in items),
                    acs=round(score / rounds, 2) if rounds else 0.0,
                    damage=int(sum(item.damage for item in items)),
                    headshots=sum(item.headshots for item in items),
                    bodyshots=sum(item.bodyshots for item in items),
                    legshots=sum(item.legshots for item in items),
                    score=score,
                    performance_score=(
                        round(
                            sum(
                                item.performance_score
                                for item in items
                                if item.performance_score is not None
                            )
                            / sum(item.performance_score is not None for item in items),
                            2,
                        )
                        if any(item.performance_score is not None for item in items)
                        else None
                    ),
                )
            )

        if use_cache:
            set_cached(
                db,
                cache_key=cache_key,
                game=self.game,
                provider=self.provider_name,
                url=f"{BASE_URL}/valorant/v4/matches",
                payload=[item.model_dump(mode="json") for item in stats],
                ttl_seconds=STATS_TTL_SECONDS,
            )
        return stats
