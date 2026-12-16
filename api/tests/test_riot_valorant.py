import asyncio

import httpx

from app.routers.valorant import get_map_stats
from app.services.riot import RiotValorantProvider


def test_riot_provider_resolves_account() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "americas.api.riotgames.com"
        assert request.url.path == "/riot/account/v1/accounts/by-riot-id/Player One/TAG"
        assert request.headers["X-Riot-Token"] == "test-key"
        return httpx.Response(
            200,
            json={"puuid": "puuid-1", "gameName": "Player One", "tagLine": "TAG"},
        )

    transport = httpx.MockTransport(handler)
    async def run() -> dict:
        async with httpx.AsyncClient(transport=transport) as client:
            provider = RiotValorantProvider("test-key", client=client)
            return await provider.get_account("Player One", "TAG")

    account = asyncio.run(run())

    assert account["puuid"] == "puuid-1"


def test_riot_provider_passes_match_list_pagination() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["startIndex"] == "3"
        assert request.url.params["count"] == "7"
        return httpx.Response(
            200,
            json={"puuid": "puuid-1", "History": ["match-1", "match-2"]},
        )

    transport = httpx.MockTransport(handler)
    async def run() -> dict:
        async with httpx.AsyncClient(transport=transport) as client:
            provider = RiotValorantProvider("test-key", client=client)
            return await provider.get_match_ids("puuid-1", start=3, count=7)

    payload = asyncio.run(run())

    assert payload == {"puuid": "puuid-1", "history": ["match-1", "match-2"]}


class FixtureValorantProvider:
    async def get_match_ids(self, puuid: str, start: int = 0, count: int = 20) -> dict:
        return {"puuid": puuid, "history": ["match-1", "match-2"]}

    async def get_match(self, match_id: str) -> dict:
        return {
            "matchInfo": {
                "matchId": match_id,
                "mapId": "/Game/Maps/Ascent/Ascent",
            },
            "players": [
                {
                    "puuid": "puuid-1",
                    "teamId": "Blue",
                    "characterId": "Sage",
                }
            ],
            "teams": [
                {"teamId": "Blue", "won": match_id == "match-1", "roundsWon": 13, "roundsPlayed": 24},
                {"teamId": "Red", "won": match_id == "match-2", "roundsWon": 11, "roundsPlayed": 24},
            ],
        }


def test_map_stats_aggregate_match_and_round_results() -> None:
    result = asyncio.run(
        get_map_stats(
            puuid="puuid-1",
            count=20,
            _user=object(),
            provider=FixtureValorantProvider(),
        )
    )

    assert len(result) == 1
    assert result[0]["map_name"] == "Ascent"
    assert result[0]["matches"] == 2
    assert result[0]["wins"] == 1
    assert result[0]["losses"] == 1
    assert result[0]["win_rate"] == 0.5
    assert result[0]["side_data_available"] is False
