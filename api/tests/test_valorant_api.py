import asyncio
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

from app.core.database import Base, get_db
from app.games.valorant.henrik_provider import HenrikValorantProvider
from app.main import app
from app.models import GameAccount, Rating
from app.providers.base import (
    NormalizedMatch,
    PlayerProfile,
    ProviderAuthorizationError,
)
from app.routers.valorant import get_valorant_provider
from app.games.valorant.service import _persist_match
from app.services.rate_limit import limiter
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from tests.test_henrik_valorant_provider import FakeProviderHttp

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


async def override_provider():
    provider = HenrikValorantProvider(http=FakeProviderHttp(), api_key="HENRIK-test")
    try:
        yield provider
    finally:
        await provider.aclose()


class ForbiddenValorantProvider:
    provider_name = "henrik"

    async def fetch_profile(self, *args, **kwargs):
        raise ProviderAuthorizationError("HenrikDev access was denied.")

    async def aclose(self):
        return None


async def override_forbidden_provider():
    yield ForbiddenValorantProvider()


class QueueRecordingValorantProvider:
    provider_name = "henrik"

    def __init__(self) -> None:
        self.queues: list[str] = []

    async def fetch_profile(self, game_name, tag_line, *, region="eu", platform="pc", **kwargs):
        return PlayerProfile(
            game="valorant",
            provider=self.provider_name,
            game_name=game_name,
            tag_line=tag_line,
            region=region,
            platform=platform,
            external_id="player-puuid",
        )

    async def fetch_matches(self, game_name, tag_line, *, queue="all", **kwargs):
        self.queues.append(queue)
        return []

    async def aclose(self):
        return None


class MultiQueueValorantProvider:
    provider_name = "henrik"

    def __init__(self) -> None:
        self.matches = [
            NormalizedMatch(
                game="valorant",
                provider=self.provider_name,
                external_id=f"{queue}-match",
                player_ref="player-puuid",
                queue=queue,
                map_name="Ascent",
                played_at=datetime(2026, 1, 1 if queue == "competitive" else 3, tzinfo=UTC),
                character="Jett",
                team_id="Blue",
                result="win",
                kills=20,
                deaths=10,
                assists=5,
                rounds=5 if queue == "competitive" else 20,
                won_rounds=3 if queue == "competitive" else 13,
                acs=210,
                score=4200,
                damage=3000,
                headshots=12,
                bodyshots=15,
                legshots=3,
                kast_rounds=16,
                raw=(
                    {
                        "teams": [{"team_id": "Blue"}, {"team_id": "Red"}],
                        "rounds": [
                            {"id": 0, "winning_team": "Blue", "winning_team_role": "Attacker"},
                            {"id": 1, "winning_team": "Red", "winning_team_role": "Attacker"},
                            {"id": 2, "winning_team": "Red", "winning_team_role": "Defender"},
                            {"id": 3, "winning_team": "Blue", "winning_team_role": "Defender"},
                            {"id": 4, "winning_team": "Blue", "winning_team_role": "Attacker"},
                        ],
                    }
                    if queue == "competitive"
                    else {
                        "teams": [{"team_id": "Blue"}, {"team_id": "Red"}],
                        "rounds": [
                            {"id": 0, "winning_team": "Blue", "winning_team_role": "Attacker"}
                        ],
                    }
                ),
            )
            for queue in ("competitive", "unrated")
        ]

    async def fetch_profile(self, game_name, tag_line, *, region="eu", platform="pc", **kwargs):
        return PlayerProfile(
            game="valorant",
            provider=self.provider_name,
            game_name=game_name,
            tag_line=tag_line,
            region=region,
            platform=platform,
            external_id="player-puuid",
        )

    async def fetch_matches(self, game_name, tag_line, *, queue="all", limit=20, **kwargs):
        matches = self.matches
        if queue.lower() != "all":
            matches = [match for match in matches if match.queue.casefold() == queue.casefold()]
        return matches[:limit]

    async def aclose(self):
        return None


queue_recording_provider = QueueRecordingValorantProvider()
multi_queue_provider = MultiQueueValorantProvider()


async def override_queue_recording_provider():
    yield queue_recording_provider


async def override_multi_queue_provider():
    yield multi_queue_provider


def register(client: TestClient, email: str) -> None:
    response = client.post(
        "/auth/register",
        json={"email": email, "password": "correct horse battery"},
    )
    assert response.status_code == 201, response.text


def test_default_valorant_provider_is_henrik() -> None:
    async def scenario() -> None:
        generator = get_valorant_provider()
        provider = await generator.__anext__()
        try:
            assert provider.provider_name == "henrik"
        finally:
            await generator.aclose()

    asyncio.run(scenario())


def test_valorant_sync_defaults_to_all_game_modes() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_valorant_provider] = override_queue_recording_provider
    limiter.reset()
    queue_recording_provider.queues.clear()
    try:
        with TestClient(app) as client:
            register(client, "valorant-all-modes@example.com")
            created = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "TestPlayer#TEST", "region": "eu"},
            )
            assert created.status_code == 201, created.text
            account_id = created.json()["id"]
            sync = client.post(f"/valorant/accounts/{account_id}/sync", json={"limit": 1})
            assert sync.status_code == 200, sync.text
            assert sync.json()["queue"] == "all"
            assert queue_recording_provider.queues == ["all"]
            queue_recording_provider.queues.clear()
            competitive_sync = client.post(
                f"/valorant/accounts/{account_id}/sync",
                json={"queue": "competitive", "limit": 1},
            )
            assert competitive_sync.status_code == 200, competitive_sync.text
            assert competitive_sync.json()["queue"] == "competitive"
            assert competitive_sync.json()["matches_fetched"] == 0
            assert queue_recording_provider.queues == ["competitive"]
            weaknesses = client.get(f"/valorant/accounts/{account_id}/weaknesses")
            assert weaknesses.status_code == 200, weaknesses.text
            assert weaknesses.json()["status"] == "insufficient_data"
            assert weaknesses.json()["focus_areas"] == []
            assert weaknesses.json()["message"]
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_valorant_provider, None)
        Base.metadata.drop_all(bind=test_engine)


def test_valorant_stats_filter_each_stored_queue_independently() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_valorant_provider] = override_multi_queue_provider
    limiter.reset()
    try:
        with TestClient(app) as client:
            register(client, "valorant-queue-filters@example.com")
            created = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "QueuePlayer#TEST", "region": "eu"},
            )
            assert created.status_code == 201, created.text
            account_id = created.json()["id"]
            sync = client.post(
                f"/valorant/accounts/{account_id}/sync",
                json={"queue": "all", "limit": 20},
            )
            assert sync.status_code == 200, sync.text
            assert sync.json()["matches_fetched"] == 2

            competitive = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"queue": "competitive"},
            )
            unrated = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"queue": "unrated"},
            )
            all_queues = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"queue": "all"},
            )
            for response, queue in ((competitive, "competitive"), (unrated, "unrated")):
                assert response.status_code == 200, response.text
                assert response.json()["summary"]["games"] == 1
                assert {match["queue"] for match in response.json()["matches"]} == {queue}
                assert response.json()["available_queues"] == ["competitive", "unrated"]
            assert all_queues.status_code == 200, all_queues.text
            assert all_queues.json()["summary"]["games"] == 2
            map_stats = all_queues.json()["by_map"][0]
            assert map_stats["attack_rounds_won"] == 2
            assert map_stats["attack_rounds_played"] == 3
            assert map_stats["attack_win_rate"] == 66.67
            assert map_stats["defense_rounds_won"] == 1
            assert map_stats["defense_rounds_played"] == 2
            assert map_stats["defense_win_rate"] == 50.0
            assert map_stats["side_games"] == 1
            unrated_map_stats = unrated.json()["by_map"][0]
            assert unrated_map_stats["attack_win_rate"] is None
            assert unrated_map_stats["defense_win_rate"] is None
            assert unrated_map_stats["side_games"] == 0
            date_filtered = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"queue": "all", "start_date": "2026-01-02", "end_date": "2026-01-03"},
            )
            assert date_filtered.status_code == 200, date_filtered.text
            assert date_filtered.json()["summary"]["games"] == 1
            assert {match["queue"] for match in date_filtered.json()["matches"]} == {"unrated"}
            assert date_filtered.json()["filters"]["start_date"] == "2026-01-02"
            date_rating = client.get(
                f"/valorant/accounts/{account_id}/rating",
                params={"queue": "all", "start_date": "2026-01-02", "end_date": "2026-01-03"},
            )
            assert date_rating.status_code == 404, date_rating.text
            assert "At least 5 eligible matches" in date_rating.json()["detail"]
            date_weaknesses = client.get(
                f"/valorant/accounts/{account_id}/weaknesses",
                params={"queue": "all", "start_date": "2026-01-02", "end_date": "2026-01-03"},
            )
            assert date_weaknesses.status_code == 200, date_weaknesses.text
            assert date_weaknesses.json()["status"] == "insufficient_data"
            invalid_range = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"start_date": "2026-01-04", "end_date": "2026-01-02"},
            )
            assert invalid_range.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_valorant_provider, None)
        Base.metadata.drop_all(bind=test_engine)


def test_valorant_weaknesses_use_persisted_rating() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    limiter.reset()
    categories = {
        key: {
            "label": key.title(),
            "score": score,
            "weight": 0.5,
            "estimated": True,
            "metrics": [
                {
                    "key": f"{key}_metric",
                    "label": f"{key.title()} metric",
                    "value": score / 10,
                    "unit": "%",
                    "percentile": score,
                    "weight": 1.0,
                }
            ],
        }
        for key, score in (("combat", 75.0), ("consistency", 35.0), ("utility", 52.0), ("impact", 20.0))
    }
    try:
        with TestClient(app) as client:
            register(client, "valorant-weakness@example.com")
            created = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "TestPlayer#TEST", "region": "eu"},
            )
            assert created.status_code == 201, created.text
            account_id = created.json()["id"]
            with TestSession() as db:
                db.add(
                    Rating(
                        game_account_id=account_id,
                        game="valorant",
                        scope="valorant:all",
                        overall=46.0,
                        categories_json=categories,
                        explanation_json={},
                    )
                )
                db.commit()

            legacy_response = client.get(
                f"/valorant/accounts/{account_id}/weaknesses",
                params={"queue": "all"},
            )
            assert legacy_response.status_code == 200
            assert legacy_response.json()["status"] == "insufficient_data"

            with TestSession() as db:
                rating = db.scalar(
                    select(Rating).where(
                        Rating.game_account_id == account_id,
                        Rating.game == "valorant",
                        Rating.scope == "valorant:all",
                    )
                )
                assert rating is not None
                rating.explanation_json = {
                    "source": "account_personal_history",
                    "version": "personal-v1",
                }
                db.commit()

            response = client.get(
                f"/valorant/accounts/{account_id}/weaknesses",
                params={"queue": "all"},
            )
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["status"] == "ready"
            assert [area["key"] for area in body["focus_areas"]] == [
                "impact",
                "consistency",
                "utility",
            ]
            assert body["focus_areas"][0]["metrics"][0]["value"] == categories["impact"]["metrics"][0]["value"]
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)
        limiter.reset()


def test_riot_account_linking_and_ownership_isolation() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            assert client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "Player#EUW", "region": "eu"},
            ).status_code == 401
            register(client, "owner@example.com")

            invalid = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "not-a-riot-id", "region": "eu"},
            )
            assert invalid.status_code == 422
            invalid_game = client.post(
                "/accounts",
                json={"game": "lol", "riot_id": "Player#EUW", "region": "eu"},
            )
            assert invalid_game.status_code == 422

            created = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "foeluvhartyuann#vogue", "region": "EU"},
            )
            assert created.status_code == 201, created.text
            body = created.json()
            assert body["riot_id"] == "foeluvhartyuann#vogue"
            assert body["verified"] is False
            assert body["region"] == "eu"
            assert body["game"] == "valorant"
            account_id = body["id"]

            duplicate = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "foeluvhartyuann#vogue", "region": "eu"},
            )
            assert duplicate.status_code == 409

            listed = client.get("/accounts")
            assert listed.status_code == 200
            assert [item["id"] for item in listed.json()] == [account_id]
            assert client.get("/accounts", params={"game": "league"}).json() == []
            assert len(client.get("/accounts", params={"game": "valorant"}).json()) == 1

            unsynced = client.get(f"/valorant/accounts/{account_id}/stats")
            assert unsynced.status_code == 404
            unsynced_weaknesses = client.get(f"/valorant/accounts/{account_id}/weaknesses")
            assert unsynced_weaknesses.status_code == 200
            assert unsynced_weaknesses.json()["status"] == "insufficient_data"

            client.post("/auth/logout")
            register(client, "other@example.com")
            assert client.get("/accounts").json() == []
            assert client.get(f"/valorant/accounts/{account_id}/stats").status_code == 404
            assert client.get(f"/valorant/accounts/{account_id}/weaknesses").status_code == 404
            assert (
                client.post(
                    f"/valorant/accounts/{account_id}/sync",
                    json={"queue": "competitive", "limit": 20},
                ).status_code
                == 404
            )
            assert client.delete(f"/accounts/{account_id}").status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)


def test_valorant_provider_authorization_error_is_actionable() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_valorant_provider] = override_forbidden_provider
    try:
        with TestClient(app) as client:
            register(client, "riot-denied@example.com")
            created = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "TestPlayer#TEST", "region": "eu"},
            )
            assert created.status_code == 201
            account_id = created.json()["id"]
            response = client.post(
                f"/valorant/accounts/{account_id}/sync",
                json={"queue": "competitive", "limit": 20},
            )
            assert response.status_code == 503
            assert "Data source access was denied" in response.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_valorant_provider, None)
        Base.metadata.drop_all(bind=test_engine)


def test_valorant_sync_stats_and_rating_endpoints() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_valorant_provider] = override_provider
    try:
        with TestClient(app) as client:
            register(client, "valorant@example.com")
            created = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "foeluvhartyuann#vogue", "region": "eu"},
            )
            assert created.status_code == 201
            account_id = created.json()["id"]

            league_account = client.post(
                "/accounts",
                json={"game": "league", "riot_id": "SomePlayer#EUW", "region": "euw"},
            )
            assert league_account.status_code == 201
            league_id = league_account.json()["id"]
            assert client.get(f"/valorant/accounts/{league_id}/stats").status_code == 400

            sync = client.post(
                f"/valorant/accounts/{account_id}/sync",
                json={"queue": "competitive", "limit": 20},
            )
            assert sync.status_code == 200, sync.text
            sync_body = sync.json()
            assert sync_body["matches_fetched"] == 1
            assert sync_body["matches_stored"] == 1
            assert sync_body["profile_game_name"] == "TestPlayer"
            assert sync_body["rating_overall"] is None

            details = client.get(
                f"/valorant/accounts/{account_id}/matches/match-123/details"
            )
            assert details.status_code == 200, details.text
            details_body = details.json()
            assert details_body["map_name"] == "Ascent"
            assert details_body["teams"][0]["rounds_won"] == 13
            assert details_body["players"][0]["acs"] == round(5000 / 24, 2)
            assert details_body["rounds"][0]["first_blood"] == "TestPlayer#TEST"
            assert details_body["rounds"][0]["kills"][0]["killer"] == "TestPlayer#TEST"
            missing_details = client.get(
                f"/valorant/accounts/{account_id}/matches/unknown-match/details"
            )
            assert missing_details.status_code == 404

            resync = client.post(
                f"/valorant/accounts/{account_id}/sync",
                json={"queue": "competitive", "limit": 20},
            )
            assert resync.status_code == 200
            assert resync.json()["matches_existing"] == 1

            stats = client.get(f"/valorant/accounts/{account_id}/stats")
            assert stats.status_code == 200, stats.text
            stats_body = stats.json()
            assert stats_body["source"] == "henrik"
            assert "HenrikDev" in stats_body["data_source_label"]
            assert stats_body["summary"]["games"] == 1
            assert len(stats_body["matches"]) == 1
            assert stats_body["matches"][0]["provider"] == "henrik"
            assert stats_body["by_agent"] and stats_body["by_map"] and stats_body["by_role"]
            assert stats_body["summary"]["win_rate"] == round(
                stats_body["summary"]["wins"] / stats_body["summary"]["games"] * 100, 2
            )

            all_queues = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"queue": "all"},
            )
            assert all_queues.status_code == 200
            assert all_queues.json()["summary"]["games"] == 1
            all_rating = client.get(
                f"/valorant/accounts/{account_id}/rating",
                params={"queue": "all"},
            )
            assert all_rating.status_code == 404
            assert "At least 5 eligible matches" in all_rating.json()["detail"]

            agent = stats_body["by_agent"][0]["agent"]
            filtered = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"agent": agent},
            )
            assert filtered.status_code == 200
            assert all(item["agent"] == agent for item in filtered.json()["matches"])
            some_map = stats_body["by_map"][0]["map_name"]
            by_map = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"map": some_map},
            )
            assert by_map.status_code == 200
            assert by_map.json()["summary"]["games"] == stats_body["by_map"][0]["games"]
            empty_filter = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"queue": "deathmatch"},
            )
            assert empty_filter.status_code == 404

            rating = client.get(f"/valorant/accounts/{account_id}/rating")
            assert rating.status_code == 404
            assert "At least 5 eligible matches" in rating.json()["detail"]

            config = client.get("/valorant/rating-config")
            assert config.status_code == 200
            assert config.json()["game"] == "valorant"
            assert config.json()["categories"]["mechanics"]["weight"] == 0.25
            assert "points" not in config.json()["categories"]["mechanics"]["metrics"][0]

            deleted = client.delete(f"/accounts/{account_id}")
            assert deleted.status_code == 204
            assert client.get(f"/valorant/accounts/{account_id}/stats").status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_valorant_provider, None)
        Base.metadata.drop_all(bind=test_engine)


def test_valorant_personal_rating_endpoint_with_enough_history() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    limiter.reset()
    try:
        with TestClient(app) as client:
            register(client, "valorant-personal-rating@example.com")
            created = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "RatingPlayer#TEST", "region": "eu"},
            )
            assert created.status_code == 201, created.text
            account_id = created.json()["id"]

            async def fixture_match() -> NormalizedMatch:
                provider = HenrikValorantProvider(http=FakeProviderHttp(), api_key="HENRIK-test")
                try:
                    return (await provider.fetch_matches("TestPlayer", "TEST", queue="competitive", limit=1))[0]
                finally:
                    await provider.aclose()

            template = asyncio.run(fixture_match())
            with TestSession() as db:
                account = db.get(GameAccount, account_id)
                assert account is not None
                for index in range(15):
                    _persist_match(
                        db,
                        account,
                        template.model_copy(
                            update={
                                "external_id": f"personal-rating-match-{index}",
                                "played_at": datetime(2026, 12, 1, tzinfo=UTC) + timedelta(days=index),
                                "kills": template.kills + index,
                            }
                        ),
                    )
                db.commit()

            response = client.get(f"/valorant/accounts/{account_id}/rating")
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["source"] == "account_personal_history"
            assert body["version"] == "personal-v1"
            assert "latest 5 eligible matches" in body["benchmark_note"]
            assert "10 matches in the same queue" in body["benchmark_note"]
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)
        limiter.reset()
