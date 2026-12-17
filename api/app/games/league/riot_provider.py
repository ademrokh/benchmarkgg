from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.core.config import RIOT_API_KEY
from app.games.valorant.riot_provider import RiotApiClient
from app.providers.base import (
    GAME_LEAGUE,
    GameProvider,
    NormalizedCharacterStats,
    NormalizedMatch,
    PlayerProfile,
    ProviderError,
    ProviderUnavailableError,
)
from app.providers.cache import get_cached, make_cache_key, set_cached

PROFILE_TTL_SECONDS = 6 * 60 * 60
MATCHES_TTL_SECONDS = 10 * 60
CHAMPIONS_TTL_SECONDS = 24 * 60 * 60

PLATFORM_ALIASES = {
    "eu": "euw1",
    "euw": "euw1",
    "euw1": "euw1",
    "eune": "eun1",
    "eun1": "eun1",
    "tr": "tr1",
    "tr1": "tr1",
    "ru": "ru",
    "ru1": "ru",
    "me": "me1",
    "me1": "me1",
    "na": "na1",
    "na1": "na1",
    "br": "br1",
    "br1": "br1",
    "lan": "la1",
    "la1": "la1",
    "las": "la2",
    "la2": "la2",
    "kr": "kr",
    "kr1": "kr",
    "jp": "jp1",
    "jp1": "jp1",
    "oc": "oc1",
    "oce": "oc1",
    "oc1": "oc1",
    "ph": "ph2",
    "ph2": "ph2",
    "sg": "sg2",
    "sg2": "sg2",
    "th": "th2",
    "th2": "th2",
    "tw": "tw2",
    "tw2": "tw2",
    "vn": "vn2",
    "vn2": "vn2",
}

ROUTING_BY_PLATFORM = {
    "euw1": "europe",
    "eun1": "europe",
    "tr1": "europe",
    "ru": "europe",
    "me1": "europe",
    "na1": "americas",
    "br1": "americas",
    "la1": "americas",
    "la2": "americas",
    "kr": "asia",
    "jp1": "asia",
    "oc1": "sea",
    "ph2": "sea",
    "sg2": "sea",
    "th2": "sea",
    "tw2": "sea",
    "vn2": "sea",
}

QUEUE_ID_TO_KEY = {
    400: "normal",
    420: "ranked_solo",
    430: "normal",
    440: "ranked_flex",
    450: "aram",
    480: "normal",
    490: "normal",
    700: "clash",
    720: "aram_mayhem",
    900: "urf",
    1020: "one_for_all",
    1300: "nexus_blitz",
    1700: "arena",
    1750: "arena",
    1900: "urf",
}

QUEUE_KEY_TO_ID = {
    "ranked_solo": 420,
    "ranked_flex": 440,
    "normal": 400,
    "aram": 450,
    "clash": 700,
    "arena": 1700,
    "urf": 900,
    "aram_mayhem": 720,
    "one_for_all": 1020,
    "nexus_blitz": 1300,
}

VALID_ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")


def normalize_platform_region(region: str) -> str:
    normalized = region.strip().lower()
    platform = PLATFORM_ALIASES.get(normalized)
    if platform is None:
        raise ProviderUnavailableError("Unsupported League of Legends platform region.")
    return platform


def account_routing_region(platform_region: str) -> str:
    return ROUTING_BY_PLATFORM.get(platform_region, "europe")


def platform_host(platform_region: str) -> str:
    return f"https://{platform_region}.api.riotgames.com"


def regional_host(platform_region: str) -> str:
    return f"https://{account_routing_region(platform_region)}.api.riotgames.com"


def queue_key_from_id(queue_id: Any, fallback: str = "") -> str:
    try:
        numeric = int(queue_id)
    except (TypeError, ValueError):
        numeric = None
    if numeric is not None and numeric in QUEUE_ID_TO_KEY:
        return QUEUE_ID_TO_KEY[numeric]
    if numeric is not None and numeric > 0:
        return f"queue_{numeric}"
    cleaned = (fallback or "").strip().lower()
    if cleaned and cleaned not in {"all", "competitive"}:
        return cleaned
    return "other"


def normalize_role(player: dict[str, Any]) -> str:
    for field in ("teamPosition", "individualPosition"):
        value = str(player.get(field) or "").strip().upper()
        if value in VALID_ROLES:
            return value
    return "OTHER"


def _champion_details(
    champion_id: Any,
    champion_name: Any,
    champion_meta: dict[str, Any],
    version: str | None,
) -> tuple[str, str | None, str | None]:
    champions = champion_meta.get("champions") if isinstance(champion_meta, dict) else None
    champions = champions if isinstance(champions, dict) else {}
    if not version and isinstance(champion_meta, dict):
        version = champion_meta.get("version")
    raw_name = str(champion_name or "").strip()
    info = None
    if champion_id not in (None, ""):
        info = champions.get(str(champion_id))
    if info is None and raw_name:
        info = champions.get(raw_name)
    if isinstance(info, dict):
        display_name = str(info.get("name") or raw_name or "Unknown")
        key = str(info.get("key") or raw_name) or None
        icon = info.get("icon")
        if not icon and version and key:
            icon = f"https://ddragon.leagueoflegends.com/cdn/{version}/img/champion/{key}.png"
        return display_name, key, str(icon) if icon else None
    key = raw_name or None
    icon = f"https://ddragon.leagueoflegends.com/cdn/{version}/img/champion/{key}.png" if version and key else None
    return raw_name or "Unknown", key, icon


def _parse_ranked_entries(entries: Any) -> dict[str, dict[str, Any]]:
    ranked: dict[str, dict[str, Any]] = {}
    if not isinstance(entries, list):
        return ranked
    queue_map = {"RANKED_SOLO_5x5": "ranked_solo", "RANKED_FLEX_SR": "ranked_flex"}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        queue_type = str(entry.get("queueType") or "")
        key = queue_map.get(queue_type)
        if key is None:
            continue
        ranked[key] = {
            "queue_type": queue_type,
            "tier": str(entry.get("tier") or "UNRANKED").title(),
            "rank": str(entry.get("rank") or ""),
            "league_points": int(entry.get("leaguePoints") or 0),
            "wins": int(entry.get("wins") or 0),
            "losses": int(entry.get("losses") or 0),
        }
    return ranked


def _rank_name(ranked: dict[str, dict[str, Any]]) -> str | None:
    entry = ranked.get("ranked_solo") or ranked.get("ranked_flex")
    if not entry:
        return None
    rank = str(entry.get("rank") or "").strip()
    tier = str(entry.get("tier") or "").strip()
    if not tier:
        return None
    return f"{tier} {rank}".strip()


def _matchlist_params(queue: str, limit: int) -> dict[str, Any]:
    params: dict[str, Any] = {"start": 0, "count": max(1, min(limit, 100))}
    normalized = (queue or "").strip().lower()
    if not normalized or normalized == "all":
        return params
    if normalized == "normal":
        # Covers all normal queues (blind, draft, swiftplay, quickplay), not only queue 400.
        params["type"] = "normal"
    elif normalized in QUEUE_KEY_TO_ID:
        params["queue"] = QUEUE_KEY_TO_ID[normalized]
    elif normalized == "ranked":
        params["type"] = "ranked"
    elif normalized.isdigit():
        params["queue"] = int(normalized)
    elif normalized.startswith("queue_") and normalized.removeprefix("queue_").isdigit():
        params["queue"] = int(normalized.removeprefix("queue_"))
    else:
        # Riot accepts ranked/normal/tourney/tutorial as a type filter.
        params["type"] = normalized
    return params


class RiotLeagueProvider(GameProvider):
    """Official Riot Account-V1, Summoner-V4, League-V4 and Match-V5 adapter for LoL."""

    game = GAME_LEAGUE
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

    async def _fetch_champion_metadata(
        self,
        *,
        db: Session | None,
        use_cache: bool,
    ) -> dict[str, Any]:
        cache_key = make_cache_key(self.provider_name, self.game, "champions", {})
        if use_cache:
            cached = get_cached(db, cache_key)
            if isinstance(cached, dict) and isinstance(cached.get("champions"), dict):
                return cached
        try:
            versions = await self.client.get_json(
                "https://ddragon.leagueoflegends.com/api/versions.json",
                authenticated=False,
                timeout=5.0,
            )
            if not isinstance(versions, list) or not versions:
                return {"version": None, "champions": {}}
            version = str(versions[0])
            payload = await self.client.get_json(
                f"https://ddragon.leagueoflegends.com/cdn/{version}/data/en_US/champion.json",
                authenticated=False,
                timeout=5.0,
            )
            data = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(data, dict):
                return {"version": None, "champions": {}}
            champions: dict[str, dict[str, str]] = {}
            for ddragon_id, entry in data.items():
                if not isinstance(entry, dict):
                    continue
                key = str(entry.get("key") or "")
                name = str(entry.get("name") or ddragon_id)
                champion_key = str(entry.get("id") or ddragon_id)
                info = {
                    "name": name,
                    "key": champion_key,
                    "icon": f"https://ddragon.leagueoflegends.com/cdn/{version}/img/champion/{champion_key}.png",
                }
                if key:
                    champions[key] = info
                champions[champion_key] = info
            result = {"version": version, "champions": champions}
            if use_cache:
                set_cached(
                    db,
                    cache_key=cache_key,
                    game=self.game,
                    provider=self.provider_name,
                    url="https://ddragon.leagueoflegends.com/cdn/{version}/data/en_US/champion.json",
                    payload=result,
                    ttl_seconds=CHAMPIONS_TTL_SECONDS,
                )
            return result
        except (ProviderError, ValueError, TypeError, KeyError):
            # Data Dragon is enrichment for display names/icons only; never block stats on it.
            return {"version": None, "champions": {}}

    async def fetch_profile(
        self,
        game_name: str,
        tag_line: str,
        *,
        db: Session | None = None,
        region: str = "euw",
        platform: str = "pc",
        use_cache: bool = True,
        **kwargs: Any,
    ) -> PlayerProfile:
        platform_region = normalize_platform_region(region)
        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "profile",
            {"game_name": game_name.lower(), "tag_line": tag_line.lower(), "region": platform_region},
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if cached is not None:
                return PlayerProfile.model_validate(cached)

        routing = account_routing_region(platform_region)
        account_url = (
            f"https://{routing}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/"
            f"{quote(game_name, safe='')}/{quote(tag_line, safe='')}"
        )
        account = await self.client.get_json(account_url)
        if not isinstance(account, dict) or not account.get("puuid"):
            raise ProviderUnavailableError("Riot Account-V1 returned an unexpected account response.")
        puuid = str(account["puuid"])

        summoner_url = f"{platform_host(platform_region)}/lol/summoner/v4/summoners/by-puuid/{quote(puuid, safe='')}"
        summoner = await self.client.get_json(summoner_url)
        if not isinstance(summoner, dict):
            raise ProviderUnavailableError("Riot Summoner-V4 returned an unexpected summoner response.")

        summoner_id = summoner.get("id") or summoner.get("summonerId")
        ranked: dict[str, dict[str, Any]] = {}
        if summoner_id:
            entries_url = (
                f"{platform_host(platform_region)}/lol/league/v4/entries/by-summoner/{quote(str(summoner_id), safe='')}"
            )
            try:
                entries = await self.client.get_json(entries_url)
            except ProviderError:
                # Unranked players return 404; rank display is optional enrichment.
                entries = []
            ranked = _parse_ranked_entries(entries)

        champion_meta = await self._fetch_champion_metadata(db=db, use_cache=use_cache)
        ddragon_version = champion_meta.get("version")

        profile_icon_id = summoner.get("profileIconId")
        summoner_level = summoner.get("summonerLevel")
        profile = PlayerProfile(
            game=self.game,
            provider=self.provider_name,
            game_name=str(account.get("gameName") or game_name),
            tag_line=str(account.get("tagLine") or tag_line),
            region=platform_region,
            platform=platform,
            external_id=puuid,
            level=int(summoner_level) if isinstance(summoner_level, (int, float)) else None,
            rank_name=_rank_name(ranked),
            source_url=account_url,
            metadata={
                "platform_region": platform_region,
                "routing_region": routing,
                "summoner_id": str(summoner_id) if summoner_id else None,
                "profile_icon_id": int(profile_icon_id) if isinstance(profile_icon_id, (int, float)) else None,
                "summoner_level": int(summoner_level) if isinstance(summoner_level, (int, float)) else None,
                "ranked": ranked,
                "ddragon_version": ddragon_version,
            },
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
        queue: str = "ranked_solo",
        limit: int = 20,
        db: Session | None = None,
        use_cache: bool = True,
        region: str = "euw",
        platform: str = "pc",
        **kwargs: Any,
    ) -> list[NormalizedMatch]:
        platform_region = normalize_platform_region(region)
        profile = await self.fetch_profile(
            game_name,
            tag_line,
            db=db,
            region=platform_region,
            platform=platform,
            use_cache=use_cache,
        )
        puuid = profile.external_id
        if not puuid:
            raise ProviderUnavailableError("Riot Account-V1 did not provide the player PUUID.")
        routing = account_routing_region(platform_region)
        champion_meta = await self._fetch_champion_metadata(db=db, use_cache=use_cache)
        version = champion_meta.get("version") or profile.metadata.get("ddragon_version")

        queue_filter = (queue or "all").strip().lower()
        effective_limit = max(1, min(limit, 100))
        cache_key = make_cache_key(
            self.provider_name,
            self.game,
            "matches",
            {"puuid": puuid, "queue": queue_filter, "limit": effective_limit, "region": platform_region},
        )
        if use_cache:
            cached = get_cached(db, cache_key)
            if isinstance(cached, list):
                return [NormalizedMatch.model_validate(item) for item in cached]

        matchlist_url = (
            f"https://{routing}.api.riotgames.com/lol/match/v5/matches/by-puuid/{quote(puuid, safe='')}/ids"
        )
        match_ids = await self.client.get_json(matchlist_url, params=_matchlist_params(queue_filter, effective_limit))
        if not isinstance(match_ids, list):
            raise ProviderUnavailableError("Riot Match-V5 returned an unexpected match id list.")

        matches: list[NormalizedMatch] = []
        for raw_id in match_ids[:effective_limit]:
            if not isinstance(raw_id, str) or not raw_id:
                continue
            match_url = f"https://{routing}.api.riotgames.com/lol/match/v5/matches/{quote(raw_id, safe='')}"
            raw = await self.client.get_json(match_url)
            if not isinstance(raw, dict):
                raise ProviderUnavailableError("Riot Match-V5 returned an unexpected match response.")
            match = self._normalize_match(
                raw,
                puuid=puuid,
                queue_fallback=queue_filter,
                champion_meta=champion_meta,
                version=str(version) if version else None,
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
        champion_meta: dict[str, Any],
        version: str | None,
        source_url: str,
    ) -> NormalizedMatch | None:
        info = raw.get("info")
        participants = info.get("participants") if isinstance(info, dict) else None
        if not isinstance(info, dict) or not isinstance(participants, list):
            raise ProviderUnavailableError("Riot Match-V5 match is missing info or participants.")
        player = next(
            (entry for entry in participants if isinstance(entry, dict) and entry.get("puuid") == puuid),
            None,
        )
        if player is None:
            return None

        timestamp = info.get("gameStartTimestamp") or info.get("gameCreation") or info.get("gameEndTimestamp")
        if not isinstance(timestamp, (int, float)):
            raise ProviderUnavailableError("Riot Match-V5 match has no game timestamp.")
        if timestamp > 10**11:
            timestamp = timestamp / 1000.0
        played_at = datetime.fromtimestamp(timestamp, tz=timezone.utc)

        duration = info.get("gameDuration") or 0
        if isinstance(duration, (int, float)) and duration > 100_000:
            duration = duration / 1000.0
        duration_seconds = int(duration) if isinstance(duration, (int, float)) and duration > 0 else 0
        if duration_seconds <= 0:
            start_ts = info.get("gameStartTimestamp")
            end_ts = info.get("gameEndTimestamp")
            if isinstance(start_ts, (int, float)) and isinstance(end_ts, (int, float)) and end_ts > start_ts:
                duration_seconds = int((end_ts - start_ts) / 1000)

        team_id = player.get("teamId")
        team_participants = [
            entry
            for entry in participants
            if isinstance(entry, dict) and entry.get("teamId") == team_id
        ]
        team_kills = sum(int(entry.get("kills") or 0) for entry in team_participants)
        team_damage = sum(float(entry.get("totalDamageDealtToChampions") or 0) for entry in team_participants)

        role = normalize_role(player)
        opponent = None
        if role in VALID_ROLES:
            opponent = next(
                (
                    entry
                    for entry in participants
                    if isinstance(entry, dict)
                    and entry.get("teamId") != team_id
                    and str(entry.get("teamPosition") or "").strip().upper() == role
                ),
                None,
            )
            if opponent is None:
                player_individual = str(player.get("individualPosition") or "").strip().upper()
                if player_individual in VALID_ROLES:
                    opponent = next(
                        (
                            entry
                            for entry in participants
                            if isinstance(entry, dict)
                            and entry.get("teamId") != team_id
                            and str(entry.get("individualPosition") or "").strip().upper() == player_individual
                        ),
                        None,
                    )

        champion_id = player.get("championId")
        character, champion_key, champion_icon = _champion_details(
            champion_id, player.get("championName"), champion_meta, version
        )
        opponent_champion = opponent_id = opponent_key = opponent_icon = None
        if isinstance(opponent, dict):
            opponent_champion, opponent_key, opponent_icon = _champion_details(
                opponent.get("championId"), opponent.get("championName"), champion_meta, version
            )
            raw_opponent_id = opponent.get("championId")
            opponent_id = str(raw_opponent_id) if raw_opponent_id not in (None, "") else None

        cs = int(player.get("totalMinionsKilled") or 0) + int(player.get("neutralMinionsKilled") or 0)
        win = bool(player.get("win"))
        result = "win" if win else "loss"
        queue_key = queue_key_from_id(info.get("queueId"), queue_fallback)
        metadata = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
        external_id = str(info.get("matchId") or metadata.get("matchId") or raw.get("matchId") or "")

        return NormalizedMatch(
            game=GAME_LEAGUE,
            provider="riot",
            external_id=external_id,
            player_ref=puuid,
            queue=queue_key,
            map_id=str(info.get("mapId")) if info.get("mapId") is not None else None,
            map_name=str(info.get("gameMode") or "CLASSIC"),
            patch=str(info.get("gameVersion") or "") or None,
            played_at=played_at,
            duration_ms=duration_seconds * 1000 if duration_seconds else None,
            game_duration_seconds=duration_seconds,
            game_mode=str(info.get("gameMode") or "") or None,
            character_id=str(champion_id) if champion_id not in (None, "") else None,
            character=character,
            champion_key=champion_key,
            champion_icon=champion_icon,
            role=role,
            team_position=role,
            team_id=str(team_id) if team_id is not None else None,
            result=result,
            kills=int(player.get("kills") or 0),
            deaths=int(player.get("deaths") or 0),
            assists=int(player.get("assists") or 0),
            team_kills=team_kills,
            damage=float(player.get("totalDamageDealtToChampions") or 0),
            damage_taken=float(player.get("totalDamageTaken") or 0),
            team_damage=team_damage,
            cs=cs,
            vision_score=int(player.get("visionScore") or 0),
            gold_earned=int(player.get("goldEarned") or 0),
            opponent_champion=opponent_champion,
            opponent_champion_id=opponent_id,
            opponent_champion_key=opponent_key,
            opponent_champion_icon=opponent_icon,
            objective_damage=float(player.get("damageDealtToObjectives") or 0),
            turret_kills=int(player.get("turretKills") or 0),
            inhibitor_kills=int(player.get("inhibitorKills") or 0),
            double_kills=int(player.get("doubleKills") or 0),
            triple_kills=int(player.get("tripleKills") or 0),
            quadra_kills=int(player.get("quadraKills") or 0),
            penta_kills=int(player.get("pentaKills") or 0),
            wards_placed=int(player.get("wardsPlaced") or 0),
            wards_killed=int(player.get("wardsKilled") or 0),
            control_wards_bought=int(player.get("visionWardsBoughtInGame") or 0),
            players=participants,
            raw=raw,
            source_url=source_url,
        )

    async def fetch_agent_or_champion_stats(
        self,
        game_name: str,
        tag_line: str,
        *,
        queue: str = "ranked_solo",
        db: Session | None = None,
        use_cache: bool = True,
        **kwargs: Any,
    ) -> list[NormalizedCharacterStats]:
        matches = await self.fetch_matches(
            game_name,
            tag_line,
            queue=queue,
            limit=int(kwargs.get("limit", 20)),
            db=db,
            use_cache=use_cache,
            region=str(kwargs.get("region", "euw")),
            platform=str(kwargs.get("platform", "pc")),
        )
        grouped: dict[str, list[NormalizedMatch]] = defaultdict(list)
        for match in matches:
            grouped[match.character_id or match.character].append(match)
        aggregates: list[NormalizedCharacterStats] = []
        for character_id, group in grouped.items():
            aggregates.append(
                NormalizedCharacterStats(
                    game=self.game,
                    provider=self.provider_name,
                    character_id=character_id,
                    character=group[0].character,
                    role=group[0].role,
                    games=len(group),
                    wins=sum(1 for m in group if m.result == "win"),
                    losses=sum(1 for m in group if m.result == "loss"),
                    kills=sum(m.kills for m in group),
                    deaths=sum(m.deaths for m in group),
                    assists=sum(m.assists for m in group),
                    damage=int(sum(m.damage for m in group)),
                )
            )
        return aggregates
