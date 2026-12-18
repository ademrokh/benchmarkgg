import asyncio
from collections.abc import Generator

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.games.valorant.provider import OpGgValorantProvider
from app.providers.base import ProviderAuthorizationError
from app.main import app
from app.models import GameAccount
from app.routers.valorant import get_valorant_provider
from tests.test_valorant_provider import FakeProviderHttp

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
    provider = OpGgValorantProvider(http=FakeProviderHttp())
    try:
        yield provider
    finally:
        await provider.aclose()


class ForbiddenRiotProvider:
    provider_name = "riot"

    async def fetch_profile(self, *args, **kwargs):
        raise ProviderAuthorizationError("VAL-MATCH-V1 is not enabled for this key.")

    async def aclose(self):
        return None


async def override_forbidden_provider():
    yield ForbiddenRiotProvider()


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

            client.post("/auth/logout")
            register(client, "other@example.com")
            assert client.get("/accounts").json() == []
            assert client.get(f"/valorant/accounts/{account_id}/stats").status_code == 404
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


def test_riot_match_history_access_denial_is_actionable() -> None:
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
            unverified = client.post(
                f"/valorant/accounts/{account_id}/sync",
                json={"queue": "competitive", "limit": 20},
            )
            assert unverified.status_code == 403
            assert "Riot Sign On" in unverified.json()["detail"]

            # Simulate the verified state an RSO callback will establish after approval.
            with TestSession() as db:
                account = db.scalar(select(GameAccount).where(GameAccount.id == account_id))
                assert account is not None
                account.verified = True
                db.commit()

            response = client.post(
                f"/valorant/accounts/{account_id}/sync",
                json={"queue": "competitive", "limit": 20},
            )
            assert response.status_code == 503
            assert "Production API access" in response.json()["detail"]
            assert "RSO player opt-in" in response.json()["detail"]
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
            assert sync_body["matches_fetched"] == 20
            assert sync_body["matches_stored"] == 20
            assert sync_body["profile_game_name"] == "foeluvhartyuann"
            assert sync_body["rating_overall"] is not None

            resync = client.post(
                f"/valorant/accounts/{account_id}/sync",
                json={"queue": "competitive", "limit": 20},
            )
            assert resync.status_code == 200
            assert resync.json()["matches_existing"] == 20

            stats = client.get(f"/valorant/accounts/{account_id}/stats")
            assert stats.status_code == 200, stats.text
            stats_body = stats.json()
            assert stats_body["source"] == "op.gg"
            assert "op.gg" in stats_body["data_source_label"]
            assert stats_body["summary"]["games"] == 20
            assert len(stats_body["matches"]) == 20
            assert stats_body["by_agent"] and stats_body["by_map"] and stats_body["by_role"]
            assert stats_body["summary"]["win_rate"] == round(
                stats_body["summary"]["wins"] / 20 * 100, 2
            )

            all_queues = client.get(
                f"/valorant/accounts/{account_id}/stats",
                params={"queue": "all"},
            )
            assert all_queues.status_code == 200
            assert all_queues.json()["summary"]["games"] == 20
            all_rating = client.get(
                f"/valorant/accounts/{account_id}/rating",
                params={"queue": "all"},
            )
            assert all_rating.status_code == 200
            assert all_rating.json()["scope"] == "valorant:all"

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
            assert rating.status_code == 200, rating.text
            rating_body = rating.json()
            assert rating_body["overall"] == sync_body["rating_overall"]
            assert set(rating_body["categories"]) == {"mechanics", "macro", "game_sense", "consistency"}
            assert rating_body["categories"]["mechanics"]["metrics"]
            assert rating_body["categories"]["game_sense"]["estimated"] is True
            assert "Overall" in rating_body["explanation"]
            assert rating_body["categories"]["mechanics"]["explanation"].startswith("Mechanics =")
            assert rating_body["benchmark_note"]
            assert "op.gg" in rating_body["data_source_label"]

            config = client.get("/valorant/rating-config")
            assert config.status_code == 200
            assert config.json()["game"] == "valorant"
            assert config.json()["categories"]["mechanics"]["weight"] == 0.30

            deleted = client.delete(f"/accounts/{account_id}")
            assert deleted.status_code == 204
            assert client.get(f"/valorant/accounts/{account_id}/stats").status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_valorant_provider, None)
        Base.metadata.drop_all(bind=test_engine)
