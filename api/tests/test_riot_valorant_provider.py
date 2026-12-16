import asyncio
from datetime import datetime, timezone

import httpx
import pytest

from app.games.valorant.riot_provider import RiotApiClient, RiotValorantProvider
from app.providers.base import ProviderAuthorizationError, ProviderNotFoundError

PUUID = "player-puuid"
MATCH_ID = "match-123"


def response_json(payload: dict | list, request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=payload, request=request)


def test_riot_provider_resolves_account_and_normalizes_match() -> None:
    seen: list[tuple[str, str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, request.headers.get("X-Riot-Token")))
        if request.url.path.endswith("/accounts/by-riot-id/TestPlayer/TEST"):
            return response_json({"puuid": PUUID, "gameName": "TestPlayer", "tagLine": "TEST"}, request)
        if request.url.path.endswith("/val/content/v1/contents"):
            return response_json(
                {
                    "acts": [{"id": "active-act", "isActive": True}],
                    "characters": [{"id": "char-1", "name": "Jett"}],
                    "maps": [{"id": "map-1", "name": "Ascent"}],
                },
                request,
            )
        if request.url.path.endswith(f"/matchlists/by-puuid/{PUUID}"):
            assert request.url.params.get("queue") == "competitive"
            return response_json({"history": [{"matchId": MATCH_ID}]}, request)
        if request.url.path.endswith(f"/matches/{MATCH_ID}"):
            return response_json(
                {
                    "matchInfo": {
                        "matchId": MATCH_ID,
                        "mapId": "MAP-1",
                        "gameVersion": "11.00",
                        "gameStartMillis": 1_700_000_000_000,
                        "gameLengthMillis": 1_800_000,
                        "queueId": "competitive",
                        "roundsPlayed": 24,
                    },
                    "players": [
                        {
                            "puuid": PUUID,
                            "teamId": "Blue",
                            "characterId": "CHAR-1",
                            "stats": {
                                "score": 5000,
                                "kills": 20,
                                "deaths": 15,
                                "assists": 5,
                                "shots": {"headshots": 10, "bodyshots": 20, "legshots": 5},
                            },
                        }
                    ],
                    "teams": [
                        {"teamId": "Blue", "won": True, "roundsPlayed": 24, "roundsWon": 13},
                        {"teamId": "Red", "won": False, "roundsPlayed": 24, "roundsWon": 11},
                    ],
                },
                request,
            )
        return httpx.Response(404, request=request)

    async def scenario() -> None:
        client = RiotApiClient(
            "RGAPI-test-secret",
            transport=httpx.MockTransport(handler),
            min_interval_seconds=0,
        )
        provider = RiotValorantProvider(client=client)
        profile = await provider.fetch_profile("TestPlayer", "TEST", region="eu", use_cache=False)
        assert profile.provider == "riot"
        assert profile.external_id == PUUID
        assert profile.season_id == "active-act"
        assert profile.character_names["CHAR-1"] == "Jett"
        assert profile.map_names["MAP-1"] == "Ascent"

        matches = await provider.fetch_matches(
            "TestPlayer",
            "TEST",
            queue="competitive",
            region="eu",
            limit=10,
            character_names=profile.character_names,
            map_names=profile.map_names,
            use_cache=False,
        )
        assert len(matches) == 1
        match = matches[0]
        assert match.provider == "riot"
        assert match.external_id == MATCH_ID
        assert match.character == "Jett"
        assert match.map_name == "Ascent"
        assert match.result == "win"
        assert match.kills == 20
        assert match.rounds == 24
        assert match.acs == round(5000 / 24, 2)
        assert match.played_at == datetime.fromtimestamp(1_700_000_000, tz=timezone.utc)
        assert seen
        assert all(token == "RGAPI-test-secret" for _, _, token in seen)
        await client.aclose()

    asyncio.run(scenario())


def test_riot_provider_maps_forbidden_to_authorization_error() -> None:
    async def scenario() -> None:
        client = RiotApiClient(
            "RGAPI-test-secret",
            transport=httpx.MockTransport(
                lambda request: httpx.Response(403, json={"status": {"message": "Forbidden"}}, request=request)
            ),
            min_interval_seconds=0,
        )
        with pytest.raises(ProviderAuthorizationError):
            await client.get_json("https://eu.api.riotgames.com/val/match/v1/matchlists/by-puuid/test")
        await client.aclose()

    asyncio.run(scenario())


def test_riot_provider_maps_not_found() -> None:
    async def scenario() -> None:
        client = RiotApiClient(
            "RGAPI-test-secret",
            transport=httpx.MockTransport(lambda request: httpx.Response(404, request=request)),
            min_interval_seconds=0,
        )
        with pytest.raises(ProviderNotFoundError):
            await client.get_json("https://europe.api.riotgames.com/riot/account/v1/accounts/by-riot-id/missing/tag")
        await client.aclose()

    asyncio.run(scenario())


def test_riot_provider_requires_api_key() -> None:
    async def scenario() -> None:
        client = RiotApiClient("", min_interval_seconds=0)
        with pytest.raises(Exception, match="RIOT_API_KEY"):
            await client.get_json("https://europe.api.riotgames.com/riot/account/v1/accounts/by-riot-id/x/y")
        await client.aclose()

    asyncio.run(scenario())
