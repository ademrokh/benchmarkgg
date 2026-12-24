import asyncio
from datetime import datetime, timezone

import httpx
import pytest
from app.games.league.riot_provider import (
    RiotLeagueProvider,
    normalize_platform_region,
    queue_key_from_id,
)
from app.games.valorant.riot_provider import RiotApiClient
from app.providers.base import ProviderAuthorizationError, ProviderUnavailableError

PUUID = "league-player-puuid"
SUMMONER_ID = "summoner-id"
MATCH_ID = "EUW1_1234567890"


def _participant(
    *,
    puuid: str,
    team_id: int,
    position: str,
    champion_id: int,
    champion_name: str,
    win: bool,
    kills: int = 5,
    deaths: int = 3,
    assists: int = 7,
    cs: int = 210,
    damage: int = 24000,
    vision: int = 28,
) -> dict:
    return {
        "puuid": puuid,
        "teamId": team_id,
        "teamPosition": position,
        "individualPosition": position,
        "championId": champion_id,
        "championName": champion_name,
        "win": win,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "totalMinionsKilled": cs,
        "neutralMinionsKilled": 0,
        "visionScore": vision,
        "visionWardsBoughtInGame": 3,
        "wardsPlaced": 10,
        "wardsKilled": 2,
        "totalDamageDealtToChampions": damage,
        "totalDamageTaken": 18000,
        "goldEarned": 13500,
        "champLevel": 16,
    }


def _match_payload() -> dict:
    return {
        "metadata": {"matchId": MATCH_ID, "participants": [PUUID]},
        "info": {
            "gameId": 1234567890,
            "gameCreation": 1_700_000_000_000,
            "gameStartTimestamp": 1_700_000_000_000,
            "gameDuration": 1800,
            "gameMode": "CLASSIC",
            "gameVersion": "14.24.1",
            "queueId": 420,
            "participants": [
                _participant(puuid=PUUID, team_id=100, position="TOP", champion_id=266, champion_name="Aatrox", win=True),
                _participant(puuid="ally-jg", team_id=100, position="JUNGLE", champion_id=64, champion_name="LeeSin", win=True, kills=4, damage=15000),
                _participant(puuid="ally-mid", team_id=100, position="MIDDLE", champion_id=103, champion_name="Ahri", win=True, kills=6, damage=20000),
                _participant(puuid="ally-adc", team_id=100, position="BOTTOM", champion_id=222, champion_name="Jinx", win=True, kills=8, damage=26000),
                _participant(puuid="ally-sup", team_id=100, position="UTILITY", champion_id=412, champion_name="Thresh", win=True, kills=1, damage=6000),
                _participant(puuid="enemy-top", team_id=200, position="TOP", champion_id=58, champion_name="Darius", win=False, kills=2, deaths=6),
                _participant(puuid="enemy-jg", team_id=200, position="JUNGLE", champion_id=121, champion_name="Khazix", win=False),
                _participant(puuid="enemy-mid", team_id=200, position="MIDDLE", champion_id=238, champion_name="Zed", win=False),
                _participant(puuid="enemy-adc", team_id=200, position="BOTTOM", champion_id=51, champion_name="Caitlyn", win=False),
                _participant(puuid="enemy-sup", team_id=200, position="UTILITY", champion_id=89, champion_name="Leona", win=False),
            ],
        },
    }


def test_riot_league_provider_profile_and_match_normalization() -> None:
    seen: list[tuple[str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.headers.get("X-Riot-Token")))
        path = request.url.path
        if path.endswith("/accounts/by-riot-id/TestPlayer/EUW"):
            return httpx.Response(200, json={"puuid": PUUID, "gameName": "TestPlayer", "tagLine": "EUW"}, request=request)
        if path.endswith(f"/summoners/by-puuid/{PUUID}"):
            return httpx.Response(200, json={"id": SUMMONER_ID, "puuid": PUUID, "profileIconId": 4568, "summonerLevel": 312}, request=request)
        if path.endswith(f"/entries/by-summoner/{SUMMONER_ID}"):
            return httpx.Response(
                200,
                json=[
                    {
                        "queueType": "RANKED_SOLO_5x5",
                        "tier": "GOLD",
                        "rank": "II",
                        "leaguePoints": 45,
                        "wins": 30,
                        "losses": 25,
                    }
                ],
                request=request,
            )
        if path == "/api/versions.json":
            return httpx.Response(200, json=["14.24.1"], request=request)
        if path.endswith("/cdn/14.24.1/data/en_US/champion.json"):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "Aatrox": {"key": "266", "id": "Aatrox", "name": "Aatrox"},
                        "Darius": {"key": "58", "id": "Darius", "name": "Darius"},
                    }
                },
                request=request,
            )
        if path.endswith(f"/matches/by-puuid/{PUUID}/ids"):
            assert request.url.params.get("queue") == "420"
            return httpx.Response(200, json=[MATCH_ID], request=request)
        if path.endswith(f"/matches/{MATCH_ID}"):
            return httpx.Response(200, json=_match_payload(), request=request)
        return httpx.Response(404, request=request)

    async def scenario() -> None:
        client = RiotApiClient(
            "RGAPI-league-secret",
            transport=httpx.MockTransport(handler),
            min_interval_seconds=0,
        )
        provider = RiotLeagueProvider(client=client)
        profile = await provider.fetch_profile("TestPlayer", "EUW", region="euw", use_cache=False)
        assert profile.game == "league"
        assert profile.provider == "riot"
        assert profile.external_id == PUUID
        assert profile.rank_name == "Gold II"
        assert profile.level == 312
        assert profile.metadata["profile_icon_id"] == 4568
        assert profile.metadata["ranked"]["ranked_solo"]["league_points"] == 45
        assert profile.metadata["ddragon_version"] == "14.24.1"

        matches = await provider.fetch_matches("TestPlayer", "EUW", queue="ranked_solo", limit=5, region="euw", use_cache=False)
        assert len(matches) == 1
        match = matches[0]
        assert match.game == "league"
        assert match.external_id == MATCH_ID
        assert match.queue == "ranked_solo"
        assert match.character == "Aatrox"
        assert match.character_id == "266"
        assert match.champion_key == "Aatrox"
        assert match.champion_icon and "Aatrox.png" in match.champion_icon
        assert match.role == "TOP"
        assert match.opponent_champion == "Darius"
        assert match.opponent_champion_id == "58"
        assert match.opponent_champion_icon and "Darius.png" in match.opponent_champion_icon
        assert match.result == "win"
        assert match.kills == 5 and match.deaths == 3 and match.assists == 7
        assert match.cs == 210
        assert match.damage == 24000
        assert match.vision_score == 28
        assert match.team_kills == 24
        assert match.team_damage == 91000
        assert match.game_duration_seconds == 1800
        assert match.played_at == datetime.fromtimestamp(1_700_000_000, tz=timezone.utc)

        riot_requests = [token for path, token in seen if "ddragon" not in path and path not in {"/api/versions.json"} and "champion.json" not in path]
        assert riot_requests and all(token == "RGAPI-league-secret" for token in riot_requests)
        public_requests = [token for path, token in seen if path == "/api/versions.json" or "champion.json" in path]
        assert public_requests and all(token is None for token in public_requests)
        await client.aclose()

    asyncio.run(scenario())


def test_riot_league_provider_tolerates_missing_champion_metadata() -> None:
    matchlist_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/accounts/by-riot-id/TestPlayer/EUW"):
            return httpx.Response(200, json={"puuid": PUUID, "gameName": "TestPlayer", "tagLine": "EUW"}, request=request)
        if path.endswith(f"/summoners/by-puuid/{PUUID}"):
            return httpx.Response(200, json={"puuid": PUUID, "profileIconId": 1, "summonerLevel": 30}, request=request)
        if path.endswith(f"/matches/by-puuid/{PUUID}/ids"):
            matchlist_params.append(dict(request.url.params))
            return httpx.Response(200, json=[MATCH_ID], request=request)
        if path.endswith(f"/matches/{MATCH_ID}"):
            return httpx.Response(200, json=_match_payload(), request=request)
        return httpx.Response(404, request=request)

    async def scenario() -> None:
        client = RiotApiClient("RGAPI-league-secret", transport=httpx.MockTransport(handler), min_interval_seconds=0)
        provider = RiotLeagueProvider(client=client)
        profile = await provider.fetch_profile("TestPlayer", "EUW", region="euw", use_cache=False)
        assert profile.rank_name is None
        assert profile.metadata["ranked"] == {}
        matches = await provider.fetch_matches("TestPlayer", "EUW", queue="all", limit=5, region="euw", use_cache=False)
        assert len(matches) == 1
        assert matches[0].character == "Aatrox"
        assert matches[0].opponent_champion == "Darius"
        assert matchlist_params == [{"start": "0", "count": "5"}]
        await client.aclose()

    asyncio.run(scenario())


def test_unknown_league_queue_ids_remain_distinguishable() -> None:
    assert queue_key_from_id(9999) == "queue_9999"


def test_league_provider_maps_forbidden_and_rejects_unknown_region() -> None:
    async def scenario() -> None:
        client = RiotApiClient(
            "RGAPI-league-secret",
            transport=httpx.MockTransport(lambda request: httpx.Response(403, request=request)),
            min_interval_seconds=0,
        )
        provider = RiotLeagueProvider(client=client)
        with pytest.raises(ProviderAuthorizationError):
            await provider.fetch_profile("TestPlayer", "EUW", region="euw", use_cache=False)
        with pytest.raises(ProviderUnavailableError):
            normalize_platform_region("not-a-region")
        await client.aclose()

    asyncio.run(scenario())


def test_league_provider_requires_api_key() -> None:
    async def scenario() -> None:
        client = RiotApiClient("", min_interval_seconds=0)
        provider = RiotLeagueProvider(client=client)
        with pytest.raises(Exception, match="RIOT_API_KEY"):
            await provider.fetch_profile("TestPlayer", "EUW", region="euw", use_cache=False)
        await client.aclose()

    asyncio.run(scenario())
