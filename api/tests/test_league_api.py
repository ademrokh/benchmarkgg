from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.games.league.config import LEAGUE_RATING_CONFIG
from app.games.league.riot_provider import RiotLeagueProvider
from app.games.league.service import _persist_match
from app.games.league.metrics import (
    aggregate_by_champion,
    aggregate_by_role,
    aggregate_matchups,
    build_insights,
    champion_rankings,
    compute_summary,
    rating_metrics_from_summary,
    split_insights,
)
from app.games.valorant.riot_provider import RiotApiClient
from app.main import app
from app.models import GameAccount
from app.providers.base import NormalizedMatch
from app.routers.league import get_league_provider
from app.services.rate_limit import limiter
from app.services.rating import compute_rating


@pytest.fixture(autouse=True)
def reset_rate_limiter() -> Generator[None, None, None]:
    limiter.reset()
    yield
    limiter.reset()

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)


def override_get_db() -> Generator[Session, None, None]:
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


MATCHES: list[dict] = [
    # opponent, role, champion, result, kills, deaths, assists, cs, damage, vision, team_kills
    ("Darius", "TOP", "Aatrox", "win", 6, 2, 8, 220, 26000, 28, 28),
    ("Darius", "TOP", "Aatrox", "win", 4, 3, 9, 210, 23000, 30, 30),
    ("Yorick", "TOP", "Aatrox", "win", 5, 2, 10, 230, 25000, 32, 30),
    ("Yorick", "TOP", "Aatrox", "loss", 2, 6, 4, 190, 16000, 22, 25),
    ("Darius", "TOP", "Aatrox", "loss", 1, 7, 3, 180, 14000, 20, 22),
    ("Yorick", "TOP", "Aatrox", "win", 7, 1, 6, 240, 28000, 34, 32),
    ("Darius", "TOP", "Aatrox", "win", 5, 3, 7, 215, 24000, 27, 29),
    ("Darius", "TOP", "Aatrox", "win", 3, 2, 11, 205, 21000, 29, 31),
    # Different lane: support games vs Leona / Thresh
    ("Leona", "UTILITY", "Thresh", "win", 1, 2, 18, 35, 9000, 75, 30),
    ("Leona", "UTILITY", "Thresh", "win", 0, 3, 20, 30, 8000, 70, 32),
    ("Thresh", "UTILITY", "Thresh", "loss", 1, 5, 12, 28, 7000, 60, 26),
    ("Thresh", "UTILITY", "Thresh", "loss", 0, 6, 11, 30, 6500, 58, 24),
    # Mid game with a different champion
    ("Zed", "MIDDLE", "Ahri", "win", 8, 2, 6, 200, 30000, 25, 30),
]


def make_match(index: int, spec: tuple) -> NormalizedMatch:
    opponent, role, champion, result, kills, deaths, assists, cs, damage, vision, team_kills = spec
    return NormalizedMatch(
        game="league",
        provider="riot",
        external_id=f"EUW1_{index}",
        player_ref="puuid",
        queue="ranked_solo",
        map_name="CLASSIC",
        played_at=datetime.now(timezone.utc) - timedelta(hours=index),
        duration_ms=1_800_000,
        game_duration_seconds=1800,
        character=champion,
        character_id={"Aatrox": "266", "Thresh": "412", "Ahri": "103"}[champion],
        champion_key=champion,
        champion_icon=f"https://ddragon.leagueoflegends.com/cdn/14.24.1/img/champion/{champion}.png",
        role=role,
        team_position=role,
        opponent_champion=opponent,
        opponent_champion_id={
            "Darius": "58",
            "Yorick": "83",
            "Leona": "89",
            "Thresh": "412",
            "Zed": "238",
            "Teemo": "17",
        }[opponent],
        opponent_champion_key=opponent,
        opponent_champion_icon=f"https://ddragon.leagueoflegends.com/cdn/14.24.1/img/champion/{opponent}.png",
        result=result,
        kills=kills,
        deaths=deaths,
        assists=assists,
        team_kills=team_kills,
        damage=float(damage),
        team_damage=float(damage * 3.5),
        cs=cs,
        vision_score=vision,
        gold_earned=13500,
    )


class FakeLeagueProvider:
    provider_name = "riot"

    def __init__(self) -> None:
        self.matches = [make_match(index, spec) for index, spec in enumerate(MATCHES)]
        self.calls: list[str] = []

    async def fetch_profile(self, game_name, tag_line, **kwargs):
        from app.providers.base import PlayerProfile

        self.calls.append("profile")
        return PlayerProfile(
            game="league",
            provider="riot",
            game_name=game_name,
            tag_line=tag_line,
            region="euw1",
            external_id="puuid",
            level=250,
            rank_name="Gold II",
            metadata={
                "platform_region": "euw1",
                "summoner_level": 250,
                "profile_icon_id": 4568,
                "ranked": {
                    "ranked_solo": {
                        "queue_type": "RANKED_SOLO_5x5",
                        "tier": "Gold",
                        "rank": "II",
                        "league_points": 45,
                        "wins": 30,
                        "losses": 25,
                    }
                },
                "ddragon_version": "14.24.1",
            },
        )

    async def fetch_matches(self, game_name, tag_line, *, queue="ranked_solo", limit=20, **kwargs):
        self.calls.append(f"matches:{queue}")
        if queue == "aram":
            return []
        if queue in {"ranked_solo", "all"}:
            return self.matches[:limit]
        return []

    async def fetch_agent_or_champion_stats(self, *args, **kwargs):
        return []

    async def aclose(self):
        return None


fake_provider = FakeLeagueProvider()


async def override_provider():
    yield fake_provider


def register(client: TestClient, email: str) -> None:
    response = client.post("/auth/register", json={"email": email, "password": "correct horse battery"})
    assert response.status_code == 201, response.text


def test_league_metrics_summary_matchups_and_insights() -> None:
    matches = [make_match(index, spec) for index, spec in enumerate(MATCHES)]
    summary = compute_summary(matches)
    assert summary.games == len(MATCHES)
    assert summary.cs_per_min == round(sum(m.cs for m in matches) / (len(matches) * 30), 2)
    assert summary.damage_per_min == round(sum(m.damage for m in matches) / (len(matches) * 30), 2)
    assert summary.vision_score == round(sum(m.vision_score for m in matches) / len(matches), 2)
    assert summary.kda > 0
    assert summary.kill_participation > 0
    assert summary.win_rate == round(9 / 13 * 100, 2)

    by_champion = aggregate_by_champion(matches)
    assert [item.champion for item in by_champion][0] == "Aatrox"
    most_played, highest, lowest = champion_rankings(by_champion)
    assert most_played[0].champion == "Aatrox"
    assert highest[0].win_rate >= lowest[0].win_rate

    by_role = aggregate_by_role(matches)
    assert by_role[0].role == "TOP"
    assert {item.role for item in by_role} == {"TOP", "UTILITY", "MIDDLE"}

    matchups, by_role_map, best_by_role, worst_by_role = aggregate_matchups(matches)
    assert matchups
    top_matchups = {item.opponent: item for item in by_role_map["TOP"]}
    assert top_matchups["Darius"].games == 5
    assert top_matchups["Darius"].wins == 4
    assert top_matchups["Darius"].win_rate == 80.0
    assert top_matchups["Yorick"].games == 3
    assert top_matchups["Yorick"].win_rate == round(2 / 3 * 100, 2)
    assert best_by_role["TOP"].opponent == "Darius"
    assert "TOP" not in worst_by_role
    utility = {item.opponent: item for item in by_role_map["UTILITY"]}
    assert utility["Leona"].win_rate == 100.0
    assert utility["Thresh"].win_rate == 0.0
    assert "UTILITY" not in best_by_role
    assert "UTILITY" not in worst_by_role

    minimum_matches = [
        make_match(200 + i, ("Darius", "TOP", "Aatrox", "win" if i < 4 else "loss", 5, 2, 5, 200, 20000, 25, 30))
        for i in range(5)
    ]
    minimum_matches += [
        make_match(210 + i, ("Yorick", "TOP", "Aatrox", "win" if i == 0 else "loss", 2, 6, 4, 180, 15000, 20, 25))
        for i in range(5)
    ]
    minimum_matches += [
        make_match(220 + i, ("Teemo", "TOP", "Aatrox", "win", 8, 1, 6, 230, 28000, 30, 30)) for i in range(4)
    ]
    _, _, minimum_best, minimum_worst = aggregate_matchups(minimum_matches)
    assert minimum_best["TOP"].opponent == "Darius"
    assert minimum_worst["TOP"].opponent == "Yorick"

    insights = build_insights(summary, "TOP")
    strengths, focus_areas, plan = split_insights(insights)
    assert insights
    assert strengths
    assert all(item.advice for item in insights)
    assert plan and len(plan) <= 3

    weak_summary = compute_summary(
        [
            make_match(100, ("Darius", "TOP", "Aatrox", "loss", 1, 9, 1, 80, 6000, 5, 30)),
            make_match(101, ("Darius", "TOP", "Aatrox", "loss", 0, 8, 2, 90, 7000, 6, 28)),
        ]
    )
    weak_insights = build_insights(weak_summary, "TOP")
    weak_strengths, weak_focus, weak_plan = split_insights(weak_insights)
    assert not weak_strengths
    weak_focus_keys = {item.key for item in weak_insights if item.status == "focus"}
    assert weak_focus_keys >= {"damage_per_min", "cs_per_min", "vision_score_per_min", "kda"}
    assert weak_focus and all(item.status == "focus" for item in weak_focus)
    assert len(weak_plan) == 3
    assert all(item.action for item in weak_plan)

    rating = compute_rating(rating_metrics_from_summary(summary), LEAGUE_RATING_CONFIG)
    assert 0 <= rating["overall"] <= 100
    assert set(rating["categories"]) == {"combat", "farming", "vision", "consistency", "impact"}
    assert all(category["metrics"] for category in rating["categories"].values())


def test_league_champion_rankings_never_overlap() -> None:
    tied_matches = [
        make_match(300, ("Darius", "TOP", "Aatrox", "win", 5, 2, 5, 200, 20000, 25, 30)),
        make_match(301, ("Darius", "TOP", "Aatrox", "loss", 1, 6, 4, 180, 15000, 20, 25)),
        make_match(302, ("Darius", "TOP", "Thresh", "win", 2, 3, 12, 40, 9000, 70, 30)),
        make_match(303, ("Darius", "TOP", "Thresh", "loss", 1, 5, 10, 35, 8000, 60, 28)),
        make_match(304, ("Darius", "TOP", "Ahri", "win", 6, 2, 7, 210, 26000, 28, 30)),
        make_match(305, ("Darius", "TOP", "Ahri", "loss", 2, 4, 5, 190, 17000, 22, 27)),
    ]
    _, highest, lowest = champion_rankings(aggregate_by_champion(tied_matches))
    highest_names = {item.champion for item in highest}
    lowest_names = {item.champion for item in lowest}
    assert highest_names
    assert lowest_names
    assert highest_names.isdisjoint(lowest_names)
    assert len(highest_names) + len(lowest_names) == 3

    single_champion = tied_matches[:2]
    _, single_highest, single_lowest = champion_rankings(aggregate_by_champion(single_champion))
    assert [item.champion for item in single_highest] == ["Aatrox"]
    assert single_lowest == []


def test_league_sync_defaults_to_all_queues() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_league_provider] = override_provider
    fake_provider.calls.clear()
    try:
        with TestClient(app) as client:
            register(client, "all-queues@example.com")
            created = client.post(
                "/accounts",
                json={"game": "league", "riot_id": "AllQueues#EUW", "region": "euw"},
            )
            assert created.status_code == 201, created.text
            sync = client.post(f"/league/accounts/{created.json()['id']}/sync", json={})
            assert sync.status_code == 200, sync.text
            assert sync.json()["queue"] == "all"
            assert "matches:all" in fake_provider.calls
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_league_provider, None)
        Base.metadata.drop_all(bind=test_engine)


def test_league_account_linking_ownership_and_sync_stats_rating() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_league_provider] = override_provider
    try:
        with TestClient(app) as client:
            assert client.post(
                "/accounts",
                json={"game": "league", "riot_id": "Player#EUW", "region": "euw"},
            ).status_code == 401
            register(client, "league@example.com")
            created = client.post(
                "/accounts",
                json={"game": "league", "riot_id": "HiddenJuke#EUW", "region": "EUW"},
            )
            assert created.status_code == 201, created.text
            account_id = created.json()["id"]
            assert created.json()["game"] == "league"
            assert created.json()["region"] == "euw"

            valorant_account = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "HiddenJuke#EUW", "region": "eu"},
            )
            assert valorant_account.status_code == 201
            valorant_id = valorant_account.json()["id"]
            assert client.get(f"/league/accounts/{valorant_id}/stats").status_code == 400
            assert (
                client.post(
                    f"/league/accounts/{valorant_id}/sync",
                    json={"queue": "ranked_solo", "limit": 20},
                ).status_code
                == 400
            )

            unsynced = client.get(f"/league/accounts/{account_id}/stats")
            assert unsynced.status_code == 404

            sync = client.post(
                f"/league/accounts/{account_id}/sync",
                json={"queue": "ranked_solo", "limit": 20},
            )
            assert sync.status_code == 200, sync.text
            sync_body = sync.json()
            assert sync_body["matches_fetched"] == len(MATCHES)
            assert sync_body["matches_stored"] == len(MATCHES)
            assert sync_body["matches_existing"] == 0
            assert sync_body["profile_game_name"] == "HiddenJuke"
            assert sync_body["rating_overall"] is None
            assert sync_body["summoner_level"] == 250
            assert sync_body["profile_icon_id"] == 4568
            assert sync_body["ranked"]["ranked_solo"]["tier"] == "Gold"

            resync = client.post(
                f"/league/accounts/{account_id}/sync",
                json={"queue": "ranked_solo", "limit": 20},
            )
            assert resync.status_code == 200
            assert resync.json()["matches_stored"] == 0
            assert resync.json()["matches_existing"] == len(MATCHES)

            stats = client.get(f"/league/accounts/{account_id}/stats")
            assert stats.status_code == 200, stats.text
            body = stats.json()
            assert body["source"] == "riot"
            assert "Riot Games API" in body["data_source_label"]
            assert body["summary"]["games"] == len(MATCHES)
            assert body["summary"]["cs_per_min"] > 0
            assert body["summary"]["damage_per_min"] > 0
            assert body["summary"]["vision_score"] > 0
            assert body["summary"]["kda"] > 0
            assert body["summary"]["kill_participation"] > 0
            assert body["profile"]["summoner_level"] == 250
            assert body["profile"]["profile_icon_url"].endswith("/img/profileicon/4568.png")
            assert body["most_played_champions"][0]["champion"] == "Aatrox"
            highest_names = {item["champion"] for item in body["highest_winrate_champions"]}
            lowest_names = {item["champion"] for item in body["lowest_winrate_champions"]}
            assert body["highest_winrate_champions"][0]["win_rate"] >= body["lowest_winrate_champions"][0]["win_rate"]
            assert highest_names.isdisjoint(lowest_names)
            assert body["by_role"]
            assert body["best_matchup_by_role"]["TOP"]["opponent"] == "Darius"
            assert body["best_matchup_by_role"]["TOP"]["win_rate"] == 80.0
            assert "TOP" not in body["worst_matchup_by_role"]
            assert body["matchups_by_role"]["UTILITY"]
            assert "UTILITY" not in body["best_matchup_by_role"]
            assert body["strengths"] and body["improvement_plan"]
            assert isinstance(body["focus_areas"], list)
            assert body["profile"]["ranked"]["ranked_solo"]["tier"] == "Gold"
            assert len(body["matches"]) == len(MATCHES)
            first_match = body["matches"][0]
            assert first_match["champion"] == "Aatrox"
            assert first_match["opponent"] == "Darius"
            assert first_match["role_label"] == "Top"
            assert first_match["queue_label"] == "Ranked Solo/Duo"

            all_stats = client.get(f"/league/accounts/{account_id}/stats", params={"queue": "all"})
            assert all_stats.status_code == 200
            assert all_stats.json()["summary"]["games"] == len(MATCHES)

            top_only = client.get(f"/league/accounts/{account_id}/stats", params={"role": "TOP"})
            assert top_only.status_code == 200
            assert all(item["role"] == "TOP" for item in top_only.json()["matches"])
            assert "UTILITY" not in top_only.json()["matchups_by_role"]

            by_champion = client.get(f"/league/accounts/{account_id}/stats", params={"champion": "Ahri"})
            assert by_champion.status_code == 200
            assert by_champion.json()["summary"]["games"] == 1
            assert by_champion.json()["matches"][0]["champion"] == "Ahri"

            empty_filter = client.get(f"/league/accounts/{account_id}/stats", params={"queue": "aram"})
            assert empty_filter.status_code == 404

            with TestSession() as db:
                account = db.get(GameAccount, account_id)
                assert account is not None
                for index in range(7):
                    _persist_match(db, account, make_match(100 + index, MATCHES[index]))
                db.commit()

            rating = client.get(f"/league/accounts/{account_id}/rating")
            assert rating.status_code == 200, rating.text
            rating_body = rating.json()
            assert rating_body["game"] == "league"
            assert rating_body["source"] == "account_personal_history"
            assert rating_body["version"] == "personal-v1"
            assert set(rating_body["categories"]) == {"combat", "farming", "vision", "consistency", "impact"}
            assert rating_body["categories"]["combat"]["metrics"]
            assert "Overall" in rating_body["explanation"]
            assert rating_body["benchmark_note"]
            all_rating = client.get(f"/league/accounts/{account_id}/rating", params={"queue": "all"})
            assert all_rating.status_code == 200
            assert all_rating.json()["scope"] == "league:all"
            weaknesses = client.get(
                f"/league/accounts/{account_id}/weaknesses",
                params={"queue": "all"},
            )
            assert weaknesses.status_code == 200, weaknesses.text
            weakness_body = weaknesses.json()
            assert weakness_body["status"] == "ready"
            assert len(weakness_body["focus_areas"]) == 3
            for area in weakness_body["focus_areas"]:
                source_category = all_rating.json()["categories"][area["key"]]
                assert area["score"] == source_category["score"]
                assert area["weight"] == source_category["weight"]
                for metric in area["metrics"]:
                    source_metric = next(
                        item
                        for item in source_category["metrics"]
                        if item["key"] == metric["key"]
                    )
                    assert metric["value"] == source_metric["value"]
                    assert metric["percentile"] == source_metric["percentile"]
                    assert metric["weight"] == source_metric["weight"]

            config = client.get("/league/rating-config")
            assert config.status_code == 200
            assert config.json()["game"] == "league"
            assert "combat" in config.json()["categories"]
            assert "points" not in config.json()["categories"]["combat"]["metrics"][0]

            client.post("/auth/logout")
            register(client, "intruder@example.com")
            assert client.get(f"/league/accounts/{account_id}/stats").status_code == 404
            assert client.get(f"/league/accounts/{account_id}/rating").status_code == 404
            assert client.get(f"/league/accounts/{account_id}/weaknesses").status_code == 404
            assert (
                client.post(
                    f"/league/accounts/{account_id}/sync",
                    json={"queue": "ranked_solo", "limit": 20},
                ).status_code
                == 404
            )
            assert client.delete(f"/accounts/{account_id}").status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_league_provider, None)
        Base.metadata.drop_all(bind=test_engine)


def test_league_sync_falls_back_to_all_queues_when_ranked_is_empty() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_league_provider] = override_provider
    try:
        with TestClient(app) as client:
            register(client, "fallback@example.com")
            created = client.post(
                "/accounts",
                json={"game": "league", "riot_id": "Casual#EUW", "region": "euw"},
            )
            account_id = created.json()["id"]

            # Queue "ranked_flex" has no matches with the fake provider; ranked accounts fall back to all.
            original = fake_provider.fetch_matches

            async def empty_ranked(game_name, tag_line, *, queue="ranked_solo", limit=20, **kwargs):
                if queue == "ranked_flex":
                    return []
                return await original(game_name, tag_line, queue=queue, limit=limit, **kwargs)

            fake_provider.fetch_matches = empty_ranked  # type: ignore[method-assign]
            try:
                sync = client.post(
                    f"/league/accounts/{account_id}/sync",
                    json={"queue": "ranked_flex", "limit": 20},
                )
                assert sync.status_code == 200, sync.text
                assert sync.json()["queue"] == "all"
                assert sync.json()["matches_fetched"] == len(MATCHES)
                stats = client.get(f"/league/accounts/{account_id}/stats", params={"queue": "all"})
                assert stats.status_code == 200
            finally:
                fake_provider.fetch_matches = original  # type: ignore[method-assign]
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_league_provider, None)
        Base.metadata.drop_all(bind=test_engine)


def test_league_sync_uses_riot_provider_end_to_end_with_mock_transport() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    payload = {
        "metadata": {"matchId": "EUW1_1", "participants": ["puuid-1"]},
        "info": {
            "gameStartTimestamp": 1_700_000_000_000,
            "gameDuration": 1800,
            "gameMode": "CLASSIC",
            "gameVersion": "14.24.1",
            "queueId": 420,
            "participants": [
                {
                    "puuid": "puuid-1",
                    "teamId": 100,
                    "teamPosition": "TOP",
                    "championId": 266,
                    "championName": "Aatrox",
                    "win": True,
                    "kills": 5,
                    "deaths": 2,
                    "assists": 7,
                    "totalMinionsKilled": 220,
                    "visionScore": 25,
                    "totalDamageDealtToChampions": 25000,
                    "goldEarned": 13000,
                    "teamDamage": 1,
                },
                {
                    "puuid": "puuid-2",
                    "teamId": 200,
                    "teamPosition": "TOP",
                    "championId": 58,
                    "championName": "Darius",
                    "win": False,
                    "kills": 1,
                    "deaths": 6,
                    "assists": 2,
                },
            ],
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/accounts/by-riot-id/RiotOne/EUW"):
            return httpx.Response(200, json={"puuid": "puuid-1", "gameName": "RiotOne", "tagLine": "EUW"}, request=request)
        if path.endswith("/summoners/by-puuid/puuid-1"):
            return httpx.Response(200, json={"id": "sid", "puuid": "puuid-1", "profileIconId": 10, "summonerLevel": 100}, request=request)
        if path.endswith("/entries/by-summoner/sid"):
            return httpx.Response(200, json=[], request=request)
        if path.endswith("/matches/by-puuid/puuid-1/ids"):
            return httpx.Response(200, json=["EUW1_1"], request=request)
        if path.endswith("/matches/EUW1_1"):
            return httpx.Response(200, json=payload, request=request)
        return httpx.Response(404, request=request)

    async def override_riot_provider():
        client = RiotApiClient("RGAPI-test", transport=httpx.MockTransport(handler), min_interval_seconds=0)
        provider = RiotLeagueProvider(client=client)
        try:
            yield provider
        finally:
            await provider.aclose()

    app.dependency_overrides[get_league_provider] = override_riot_provider
    try:
        with TestClient(app) as client:
            register(client, "riot-e2e@example.com")
            created = client.post(
                "/accounts",
                json={"game": "league", "riot_id": "RiotOne#EUW", "region": "euw"},
            )
            account_id = created.json()["id"]
            sync = client.post(
                f"/league/accounts/{account_id}/sync",
                json={"queue": "ranked_solo", "limit": 5},
            )
            assert sync.status_code == 200, sync.text
            assert sync.json()["matches_stored"] == 1
            stats = client.get(f"/league/accounts/{account_id}/stats")
            assert stats.status_code == 200, stats.text
            body = stats.json()
            assert body["summary"]["games"] == 1
            assert body["summary"]["kills"] == 5
            assert body["summary"]["cs_total"] == 220
            assert body["summary"]["vision_score"] == 25
            assert body["matchups"][0]["opponent"] == "Darius"
            assert body["matchups"][0]["win_rate"] == 100.0
            assert "TOP" not in body["best_matchup_by_role"]
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_league_provider, None)
        Base.metadata.drop_all(bind=test_engine)


def test_league_sync_error_is_actionable_for_forbidden_riot_key() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db

    class ForbiddenProvider:
        provider_name = "riot"

        async def fetch_profile(self, *args, **kwargs):
            from app.providers.base import ProviderAuthorizationError

            raise ProviderAuthorizationError("denied")

        async def aclose(self):
            return None

    async def override_forbidden():
        yield ForbiddenProvider()

    app.dependency_overrides[get_league_provider] = override_forbidden
    try:
        with TestClient(app) as client:
            register(client, "league-denied@example.com")
            created = client.post(
                "/accounts",
                json={"game": "league", "riot_id": "Denied#EUW", "region": "euw"},
            )
            response = client.post(
                f"/league/accounts/{created.json()['id']}/sync",
                json={"queue": "ranked_solo", "limit": 5},
            )
            assert response.status_code == 503
            assert "RIOT_API_KEY" in response.json()["detail"]
            assert "Match-V5" in response.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_league_provider, None)
        Base.metadata.drop_all(bind=test_engine)
