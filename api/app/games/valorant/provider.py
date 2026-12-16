from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.games.valorant.schemas import RawValorantMatch, ValorantStatsPayload
from app.providers.base import (
    GAME_VALORANT,
    GameProvider,
    NormalizedCharacterStats,
    NormalizedMatch,
    PlayerProfile,
    ProviderUnavailableError,
)
from app.providers.cache import get_cached, make_cache_key, set_cached
from app.providers.http import ProviderHttpClient, ProviderHttpConfig

DEFAULT_STATS_ACTION = os.getenv(
    "OPGG_VALORANT_STATS_ACTION",
    "40f84215c0839269c5bc24e38b0a8c5d0ecbf5de08",
)
DEFAULT_MATCHES_ACTION = os.getenv(
    "OPGG_VALORANT_MATCHES_ACTION",
    "4049a0e3f627049acc6980e87b25b22afb6b2a40a3",
)

RANK_NAMES = {
    0: "Unranked",
    1: "Unranked",
    2: "Unranked",
    3: "Iron 1",
    4: "Iron 2",
    5: "Iron 3",
    6: "Bronze 1",
    7: "Bronze 2",
    8: "Bronze 3",
    9: "Silver 1",
    10: "Silver 2",
    11: "Silver 3",
    12: "Gold 1",
    13: "Gold 2",
    14: "Gold 3",
    15: "Platinum 1",
    16: "Platinum 2",
    17: "Platinum 3",
    18: "Diamond 1",
    19: "Diamond 2",
    20: "Diamond 3",
    21: "Ascendant 1",
    22: "Ascendant 2",
    23: "Ascendant 3",
    24: "Immortal 1",
    25: "Immortal 2",
    26: "Immortal 3",
    27: "Radiant",
}

PROFILE_TTL_SECONDS = 6 * 60 * 60
STATS_TTL_SECONDS = 6 * 60 * 60
MATCHES_TTL_SECONDS = 60 * 60


def _decode_flight_text(html: str) -> str:
    """Join all Next.js RSC flight push payloads embedded in an op.gg page."""
    marker = "self.__next_f.push([1,"
    chunks: list[str] = []
    index = 0
    decoder = json.JSONDecoder()
    while True:
        start = html.find(marker, index)
        if start < 0:
            break
        value_start = start + len(marker)
        try:
            value, end = decoder.raw_decode(html, value_start)
        except json.JSONDecodeError:
            index = value_start
            continue
        if isinstance(value, str):
            chunks.append(value)
        index = end
    return "".join(chunks)


def _extract_json_object(text: str, key: str, required_any: tuple[str, ...]) -> dict[str, Any] | None:
    decoder = json.JSONDecoder()
    marker = f'"{key}":'
    index = 0
    while True:
        position = text.find(marker, index)
        if position < 0:
            return None
        value_start = position + len(marker)
        while value_start < len(text) and text[value_start] in " \n\r\t":
            value_start += 1
        if value_start < len(text) and text[value_start] == "{":
            try:
                value, end = decoder.raw_decode(text, value_start)
            except json.JSONDecodeError:
                index = value_start + 1
                continue
            if isinstance(value, dict) and any(name in value for name in required_any):
                return value
            index = end
        else:
            index = value_start + 1


def _resolve_season_uuid(raw_profile: dict[str, Any], meta: dict[str, Any]) -> str | None:
    """Resolve the current season UUID.

    Ranked players have a tier history entry for the active season, but unranked
    or placement accounts often only expose the numeric current season id on the
    profile and the matching UUID in ``meta.seasons``.
    """
    current_season_id = raw_profile.get("seasonId")
    if current_season_id is not None:
        for season in meta.get("seasons", []):
            if (
                isinstance(season, dict)
                and str(season.get("id")) == str(current_season_id)
                and season.get("seasonId")
            ):
                return str(season["seasonId"])
        for item in raw_profile.get("tierHistories", []):
            if isinstance(item, dict) and str(item.get("id")) == str(current_season_id):
                season_uuid = item.get("seasonId")
                if season_uuid:
                    return str(season_uuid)

    for season in meta.get("seasons", []):
        if isinstance(season, dict) and season.get("isActive") and season.get("seasonId"):
            return str(season["seasonId"])

    for item in raw_profile.get("tierHistories", []):
        if isinstance(item, dict) and item.get("seasonId"):
            return str(item["seasonId"])
    return None


def _parse_action_payload(text: str, label: str) -> Any:
    for line in text.splitlines():
        if line.startswith("1:"):
            try:
                return json.loads(line[2:])
            except json.JSONDecodeError as exc:
                raise ProviderUnavailableError(f"Could not parse op.gg {label} response.") from exc
    raise ProviderUnavailableError(
        f"Unexpected op.gg {label} response; the server action id may have rotated."
    )


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class OpGgValorantProvider(GameProvider):
    """Valorant adapter for op.gg's public profile pages and RSC server actions.

    robots.txt allows general crawling of op.gg. Fetching is throttled, cached
    in PostgreSQL, and stops immediately on 403/429 by the shared HTTP client.
    Server action ids are undocumented and can rotate when op.gg redeploys;
    override them with ``OPGG_VALORANT_STATS_ACTION`` and
    ``OPGG_VALORANT_MATCHES_ACTION`` if needed.
    """

    game = GAME_VALORANT
    provider_name = "opgg"
    base_url = "https://op.gg"

    def __init__(
        self,
        http: ProviderHttpClient | None = None,
        *,
        stats_action_id: str | None = None,
        matches_action_id: str | None = None,
    ) -> None:
        self._owns_http = http is None
        self.http = http or ProviderHttpClient(
            ProviderHttpConfig(provider="opgg-valorant", min_interval_seconds=2.0)
        )
        self.stats_action_id = stats_action_id or DEFAULT_STATS_ACTION
        self.matches_action_id = matches_action_id or DEFAULT_MATCHES_ACTION

    async def aclose(self) -> None:
        if self._owns_http:
            await self.http.aclose()

    def _slug(self, game_name: str, tag_line: str) -> str:
        return f"{game_name}-{tag_line}"

    def _profile_url(self, game_name: str, tag_line: str) -> str:
        slug = quote(self._slug(game_name, tag_line), safe="")
        return f"{self.base_url}/valorant/profile/{slug}"

    def _action_headers(self, url: str, game_name: str, tag_line: str, action_id: str) -> dict[str, str]:
        slug = self._slug(game_name, tag_line)
        tree = [
            "",
            {
                "children": [
                    ["locale", "en", "d", None],
                    {
                        "children": [
                            "valorant",
                            {
                                "children": [
                                    "profile",
                                    {
                                        "children": [
                                            ["player", slug, "d", None],
                                            {
                                                "children": [
                                                    "__PAGE__",
                                                    {},
                                                    None,
                                                    None,
                                                    0,
                                                ]
                                            },
                                            None,
                                            None,
                                            0,
                                        ]
                                    },
                                    None,
                                    None,
                                    0,
                                ]
                            },
                            None,
                            None,
                            0,
                        ]
                    },
                    None,
                    None,
                    0,
                ]
            },
            None,
            None,
            16,
        ]
        tree_json = json.dumps(tree, separators=(",", ":"))
        return {
            "Accept": "text/x-component",
            "Content-Type": "text/plain;charset=UTF-8",
            "Next-Action": action_id,
            "Next-Router-State-Tree": quote(tree_json, safe=""),
            "Origin": self.base_url,
            "Referer": url,
        }

    async def fetch_profile(
        self,
        game_name: str,
        tag_line: str,
        *,
        db: Session | None = None,
        use_cache: bool = True,
        **kwargs: Any,
    ) -> PlayerProfile:
        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "profile",
            {"game_name": game_name.lower(), "tag_line": tag_line.lower()},
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if cached is not None:
                cached_profile = PlayerProfile.model_validate(cached)
                # Older parser versions could cache a profile without a season id
                # for unranked accounts; refetch instead of failing every sync.
                if cached_profile.season_id is not None:
                    return cached_profile

        url = self._profile_url(game_name, tag_line)
        response = await self.http.request("GET", url)
        flight = _decode_flight_text(response.text)
        raw_profile = _extract_json_object(flight, "profile", ("puuid", "gameName"))
        if raw_profile is None:
            raise ProviderUnavailableError("Could not find profile data in op.gg response.")
        meta = _extract_json_object(flight, "meta", ("characters", "maps")) or {}

        character_names: dict[str, str] = {}
        character_roles: dict[str, str] = {}
        for character in meta.get("characters", []):
            if isinstance(character, dict) and character.get("characterId"):
                char_id = str(character["characterId"])
                character_names[char_id] = str(
                    character.get("name") or character.get("localizedName") or char_id
                )
                if character.get("characterRoleId"):
                    character_roles[char_id] = str(character["characterRoleId"])
        map_names: dict[str, str] = {}
        for map_entry in meta.get("maps", []):
            if isinstance(map_entry, dict) and map_entry.get("mapId"):
                map_id = str(map_entry["mapId"])
                map_names[map_id] = str(
                    map_entry.get("name") or map_entry.get("localizedName") or map_id
                )

        season_uuid = _resolve_season_uuid(raw_profile, meta)
        tier = raw_profile.get("competitiveTier")
        if tier is None and raw_profile.get("tierHistories"):
            tier = raw_profile["tierHistories"][0].get("tierId")

        profile = PlayerProfile(
            game=self.game,
            provider=self.provider_name,
            game_name=str(raw_profile.get("gameName") or game_name),
            tag_line=str(raw_profile.get("tagLine") or tag_line),
            region=str(raw_profile.get("region") or kwargs.get("region") or "").lower(),
            platform=str(raw_profile.get("platform") or kwargs.get("platform") or "pc"),
            external_id=str(raw_profile.get("puuid") or "") or None,
            level=raw_profile.get("level"),
            competitive_tier=int(tier) if tier is not None else None,
            rank_name=RANK_NAMES.get(int(tier)) if tier is not None else None,
            season_id=str(season_uuid) if season_uuid else None,
            queue_id=str(raw_profile.get("queueId") or "competitive"),
            most_character_id=str(raw_profile.get("mostCharacterId") or "") or None,
            source_url=url,
            character_names=character_names,
            map_names=map_names,
            metadata={
                "character_roles": character_roles,
                "last_updated_at": raw_profile.get("lastUpdatedAt"),
                "policy": raw_profile.get("policy"),
                "meta_version": meta.get("version"),
            },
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
        use_cache: bool = True,
        **kwargs: Any,
    ) -> list[NormalizedCharacterStats]:
        if season_id is None or character_names is None:
            profile = await self.fetch_profile(
                game_name,
                tag_line,
                db=db,
                use_cache=use_cache,
                region=kwargs.get("region"),
                platform=kwargs.get("platform"),
            )
            season_id = season_id or profile.season_id
            character_names = character_names or profile.character_names
            character_roles = character_roles or profile.metadata.get("character_roles") or {}
        if not season_id:
            raise ProviderUnavailableError("Could not determine the active Valorant season id.")

        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "agent_stats",
            {
                "game_name": game_name.lower(),
                "tag_line": tag_line.lower(),
                "queue": queue.lower(),
                "season_id": season_id,
            },
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if cached is not None:
                return [NormalizedCharacterStats.model_validate(item) for item in cached]

        url = self._profile_url(game_name, tag_line)
        headers = self._action_headers(url, game_name, tag_line, self.stats_action_id)
        body = json.dumps(
            [
                {
                    "gameName": game_name,
                    "tagLine": tag_line,
                    "seasonId": season_id,
                    "queueId": queue,
                }
            ]
        )
        response = await self.http.request("POST", url, headers=headers, content=body)
        payload = ValorantStatsPayload.model_validate(_parse_action_payload(response.text, "agent stats"))

        stats: list[NormalizedCharacterStats] = []
        for item in payload.player_character_statistics:
            char_id = item.character_id
            name = (character_names or {}).get(char_id, char_id)
            role = (character_roles or {}).get(char_id)
            stats.append(
                NormalizedCharacterStats(
                    game=self.game,
                    provider=self.provider_name,
                    character_id=char_id,
                    character=name,
                    role=role,
                    games=item.game_count,
                    wins=item.wins,
                    losses=item.defeats,
                    draws=item.draws,
                    rounds=item.rounds,
                    kills=item.kills,
                    deaths=item.deaths,
                    assists=item.assists,
                    acs=item.acs,
                    damage=item.damage,
                    headshots=item.head_shots,
                    bodyshots=item.body_shots,
                    legshots=item.leg_shots,
                    score=item.score,
                    performance_score=item.performance_score,
                )
            )
        if use_cache:
            set_cached(
                db,
                cache_key=cache_key,
                game=self.game,
                provider=self.provider_name,
                url=url,
                payload=[item.model_dump(mode="json") for item in stats],
                ttl_seconds=STATS_TTL_SECONDS,
            )
        return stats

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
        use_cache: bool = True,
        **kwargs: Any,
    ) -> list[NormalizedMatch]:
        if character_names is None or map_names is None:
            profile = await self.fetch_profile(
                game_name,
                tag_line,
                db=db,
                use_cache=use_cache,
                region=kwargs.get("region"),
                platform=kwargs.get("platform"),
            )
            character_names = character_names or profile.character_names
            map_names = map_names or profile.map_names
            character_roles = character_roles or profile.metadata.get("character_roles") or {}

        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "matches",
            {
                "game_name": game_name.lower(),
                "tag_line": tag_line.lower(),
                "queue": queue.lower(),
                "limit": limit,
            },
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if cached is not None:
                return [NormalizedMatch.model_validate(item) for item in cached]

        url = self._profile_url(game_name, tag_line)
        headers = self._action_headers(url, game_name, tag_line, self.matches_action_id)
        body = json.dumps(
            [
                {
                    "gameName": game_name,
                    "tagLine": tag_line,
                    "queueId": queue,
                    "limit": limit,
                }
            ]
        )
        response = await self.http.request("POST", url, headers=headers, content=body)
        raw_items = _parse_action_payload(response.text, "matches")
        if not isinstance(raw_items, list):
            raise ProviderUnavailableError("Unexpected op.gg matches response shape.")

        matches: list[NormalizedMatch] = []
        for raw_item in raw_items:
            raw = RawValorantMatch.model_validate(raw_item)
            char_id = raw.character_id or ""
            char_name = (character_names or {}).get(char_id, char_id or "Unknown")
            role = (character_roles or {}).get(char_id)
            map_name = (map_names or {}).get(raw.map_id or "", raw.map_id)
            if raw.draw:
                result = "draw"
            elif raw.won:
                result = "win"
            else:
                result = "loss"
            matches.append(
                NormalizedMatch(
                    game=self.game,
                    provider=self.provider_name,
                    external_id=raw.match_id,
                    player_ref=raw.puuid or "",
                    queue=raw.queue_id or queue,
                    map_id=raw.map_id,
                    map_name=map_name,
                    played_at=_to_utc(raw.game_start_date_time),
                    duration_ms=raw.game_length_millis,
                    character_id=char_id or None,
                    character=char_name,
                    role=role,
                    team_id=str(raw.team_id) if raw.team_id is not None else None,
                    result=result,
                    kills=raw.kills,
                    deaths=raw.deaths,
                    assists=raw.assists,
                    rounds=raw.rounds,
                    won_rounds=raw.won_rounds,
                    acs=raw.acs,
                    score=raw.score,
                    damage=raw.damage,
                    damage_taken=raw.damage_taken,
                    headshots=raw.head_shots,
                    bodyshots=raw.body_shots,
                    legshots=raw.leg_shots,
                    first_kills=raw.first_kills,
                    first_deaths=raw.first_deaths,
                    team_kills=raw.team_kills,
                    kast_rounds=raw.kast_rounds,
                    bomb_plantings=raw.bomb_plantings,
                    bomb_defusings=raw.bomb_defusings,
                    aces=raw.ace_count,
                    clutches=raw.clutch_count,
                    multi_kills=raw.multi_kills,
                    performance_score=raw.performance_score,
                    op_score=raw.op_score,
                    round_results=raw.round_results,
                    players=raw.players,
                    raw=raw.model_dump(mode="json"),
                    source_url=url,
                )
            )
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
