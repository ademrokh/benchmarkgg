import asyncio

import httpx
import pytest

from app.games.valorant.henrik_provider import HenrikValorantProvider
from app.providers.base import ProviderUnavailableError

ACCOUNT = {
    "status": 200,
    "data": {
        "puuid": "player-puuid",
        "region": "eu",
        "account_level": 42,
        "name": "TestPlayer",
        "tag": "TEST",
    },
}

MMR = {
    "status": 200,
    "data": {
        "account": {"name": "TestPlayer", "tag": "TEST", "puuid": "player-puuid"},
        "current": {
            "tier": {"id": 21, "name": "Ascendant 1"},
            "rr": 44,
        },
        "latest_update": {
            "season": {"id": "season-1", "short": "V25A1"},
            "date": "2026-12-18T10:00:00Z",
        },
        "seasonal": [],
        "ranked_state": {},
    },
}

MATCH = {
    "metadata": {
        "match_id": "match-123",
        "map": {"id": "map-1", "name": "Ascent"},
        "game_version": "11.00",
        "game_length_in_ms": 1_800_000,
        "started_at": "2026-12-18T10:00:00Z",
        "queue": {"id": "competitive", "name": "Competitive"},
        "season": {"id": "season-1", "short": "V25A1"},
        "platform": "pc",
    },
    "players": [
        {
            "puuid": "player-puuid",
            "name": "TestPlayer",
            "tag": "TEST",
            "team_id": "Blue",
            "agent": {"id": "agent-1", "name": "Jett"},
            "stats": {
                "score": 5000,
                "kills": 20,
                "deaths": 15,
                "assists": 5,
                "headshots": 10,
                "bodyshots": 20,
                "legshots": 5,
                "damage": {"dealt": 3000, "received": 2000},
            },
            "performance": {"score": 88.5},
        },
        {
            "puuid": "teammate-puuid",
            "team_id": "Blue",
            "agent": {"id": "agent-2", "name": "Sage"},
            "stats": {"kills": 15},
        },
    ],
    "teams": [
        {
            "team_id": "Blue",
            "won": True,
            "rounds": {"won": 13, "lost": 11},
        },
        {
            "team_id": "Red",
            "won": False,
            "rounds": {"won": 11, "lost": 13},
        },
    ],
    "rounds": [
        {
            "id": 1,
            "first_blood": {"puuid": "player-puuid", "name": "TestPlayer", "tag": "TEST", "team": "Blue"},
            "plant": {"player": {"puuid": "player-puuid"}},
            "stats": [
                {
                    "player": {"puuid": "player-puuid"},
                    "stats": {"kills": 5},
                }
            ],
        }
    ],
    "kills": [
        {
            "round": 1,
            "killer": {"puuid": "player-puuid"},
            "victim": {"puuid": "enemy-puuid"},
            "assistants": [],
        }
    ],
}


class FakeProviderHttp:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, str], dict[str, str]]] = []

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        content: str | bytes | None = None,
        params: dict | None = None,
    ) -> httpx.Response:
        self.calls.append((method, url, headers or {}, params or {}))
        if "/v1/account/" in url:
            payload = ACCOUNT
        elif "/v3/mmr/" in url:
            payload = MMR
        elif "/v4/matches/" in url:
            payload = {"status": 200, "data": [MATCH]}
        else:
            raise AssertionError(f"Unexpected URL: {url}")
        return httpx.Response(200, json=payload, request=httpx.Request(method, url))

    async def aclose(self) -> None:
        return None


def test_henrik_provider_normalizes_profile_and_match() -> None:
    async def scenario() -> None:
        http = FakeProviderHttp()
        provider = HenrikValorantProvider(http=http, api_key="HENRIK-test")
        profile = await provider.fetch_profile(
            "TestPlayer",
            "TEST",
            region="eu",
            use_cache=False,
        )
        assert profile.provider == "henrik"
        assert profile.external_id == "player-puuid"
        assert profile.level == 42
        assert profile.competitive_tier == 21
        assert profile.rank_name == "Ascendant 1"
        assert profile.season_id == "season-1"

        matches = await provider.fetch_matches(
            "TestPlayer",
            "TEST",
            region="eu",
            limit=10,
            use_cache=False,
        )
        assert len(matches) == 1
        match = matches[0]
        assert match.provider == "henrik"
        assert match.external_id == "match-123"
        assert match.player_ref == "player-puuid"
        assert match.character == "Jett"
        assert match.map_name == "Ascent"
        assert match.result == "win"
        assert match.rounds == 24
        assert match.won_rounds == 13
        assert match.kills == 20
        assert match.score == 5000
        assert match.acs == round(5000 / 24, 2)
        assert match.team_kills == 35
        assert match.first_kills == 1
        assert match.bomb_plantings == 1
        assert match.aces == 1
        assert match.kast_rounds == 1
        match_requests = [call for call in http.calls if "/v4/matches/" in call[1]]
        assert match_requests
        assert all("queue" not in call[3] for call in match_requests)

        stats = await provider.fetch_agent_or_champion_stats(
            "TestPlayer",
            "TEST",
            region="eu",
            use_cache=False,
        )
        assert len(stats) == 1
        assert stats[0].character == "Jett"
        assert stats[0].games == 1
        assert stats[0].wins == 1
        assert stats[0].score == 5000

        assert all(call[2]["Authorization"] == "HENRIK-test" for call in http.calls)

    asyncio.run(scenario())


def test_henrik_provider_requires_api_key() -> None:
    async def scenario() -> None:
        provider = HenrikValorantProvider(http=FakeProviderHttp(), api_key="")
        with pytest.raises(ProviderUnavailableError, match="HENRIK_API_KEY"):
            await provider.fetch_profile("TestPlayer", "TEST", use_cache=False)

    asyncio.run(scenario())
