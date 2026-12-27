from collections.abc import Generator
from datetime import UTC, datetime
import logging
import re

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app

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


def test_registration_login_refresh_and_logout(caplog) -> None:
    caplog.set_level(logging.INFO, logger="app.routers.auth")
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            created = client.post(
                "/auth/register",
                json={"email": "player@example.com", "password": "correct horse battery"},
            )
            assert created.status_code == 201
            assert created.json()["role"] == "casual"
            assert created.json()["email_verified"] is False
            assert client.cookies.get("benchmark_access")
            cookie_headers = created.headers.get_list("set-cookie")
            assert any(
                header.startswith("benchmark_access=")
                and "HttpOnly" in header
                and "SameSite=lax" in header
                for header in cookie_headers
            )
            old_refresh_token = client.cookies.get("benchmark_refresh")

            current_user = client.get("/auth/me")
            assert current_user.status_code == 200
            assert current_user.json()["email"] == "player@example.com"

            verification_token = re.search(r"token=([^\s]+)", caplog.text)
            assert verification_token is not None
            verified = client.get("/auth/verify-email", params={"token": verification_token.group(1)})
            assert verified.status_code == 200
            assert client.get("/auth/me").json()["email_verified"] is True

            refreshed = client.post("/auth/refresh")
            assert refreshed.status_code == 200
            assert refreshed.json()["id"] == created.json()["id"]

            client.cookies.set("benchmark_refresh", old_refresh_token, path="/auth")
            invalidated_old_session = client.post("/auth/refresh")
            assert invalidated_old_session.status_code == 401
            client.cookies.delete("benchmark_refresh", path="/auth")

            logged_in = client.post(
                "/auth/login",
                json={"email": "PLAYER@example.com", "password": "correct horse battery"},
            )
            assert logged_in.status_code == 200

            logged_out = client.post("/auth/logout")
            assert logged_out.status_code == 204
            assert client.get("/auth/me").status_code == 401
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)


def test_delete_current_user_removes_linked_data_and_preserves_shared_match() -> None:
    from app.models import (
        GameAccount,
        Match,
        MatchParticipant,
        MetricSnapshot,
        Rating,
        RefreshSession,
        User,
    )

    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            registered = client.post(
                "/auth/register",
                json={"email": "delete-me@example.com", "password": "correct horse battery"},
            )
            assert registered.status_code == 201
            user_id = registered.json()["id"]
            linked = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "Player#TEST", "region": "eu"},
            )
            assert linked.status_code == 201
            account_id = linked.json()["id"]

            with TestSession() as db:
                other_user = User(
                    email="keep-me@example.com",
                    password_hash="unused",
                    role="casual",
                )
                db.add(other_user)
                db.flush()
                other_account = GameAccount(
                    user_id=other_user.id,
                    game="valorant",
                    game_name="Other",
                    tag_line="TEST",
                    region="eu",
                    platform="pc",
                )
                shared_match = Match(
                    game="valorant",
                    provider_id="shared-match",
                    queue="competitive",
                    played_at=datetime(2026, 1, 1, tzinfo=UTC),
                    source="henrik",
                )
                screenshot_match = Match(
                    game="valorant",
                    provider_id=f"screenshot:{account_id}:match",
                    queue="competitive",
                    played_at=datetime(2026, 1, 2, tzinfo=UTC),
                    source="screenshot",
                    raw_json={"players": ["private screenshot data"]},
                )
                db.add_all([other_account, shared_match, screenshot_match])
                db.flush()

                owned_shared_participant = MatchParticipant(
                    match_id=shared_match.id,
                    game_account_id=account_id,
                    player_ref="Player#TEST",
                    character="Jett",
                    result="win",
                    is_tracked=True,
                    stats_json={"kills": 20},
                )
                retained_shared_participant = MatchParticipant(
                    match_id=shared_match.id,
                    game_account_id=other_account.id,
                    player_ref="Other#TEST",
                    character="Sage",
                    result="loss",
                    is_tracked=True,
                    stats_json={"kills": 10},
                )
                screenshot_participant = MatchParticipant(
                    match_id=screenshot_match.id,
                    game_account_id=account_id,
                    player_ref="Player#TEST",
                    character="Jett",
                    result="win",
                    is_tracked=True,
                    stats_json={"kills": 20},
                )
                db.add_all(
                    [
                        owned_shared_participant,
                        retained_shared_participant,
                        screenshot_participant,
                    ]
                )
                db.flush()
                db.add_all(
                    [
                        MetricSnapshot(
                            participant_id=owned_shared_participant.id,
                            metric="kills",
                            value=20,
                        ),
                        MetricSnapshot(
                            participant_id=retained_shared_participant.id,
                            metric="kills",
                            value=10,
                        ),
                        MetricSnapshot(
                            participant_id=screenshot_participant.id,
                            metric="kills",
                            value=20,
                        ),
                        Rating(
                            game_account_id=account_id,
                            game="valorant",
                            scope="all",
                            overall=50,
                            categories_json={},
                            explanation_json={},
                        ),
                        Rating(
                            game_account_id=other_account.id,
                            game="valorant",
                            scope="all",
                            overall=60,
                            categories_json={},
                            explanation_json={},
                        ),
                    ]
                )
                db.commit()
                shared_match_id = shared_match.id
                screenshot_match_id = screenshot_match.id
                owned_shared_participant_id = owned_shared_participant.id
                retained_participant_id = retained_shared_participant.id
                screenshot_participant_id = screenshot_participant.id

            deleted = client.delete("/auth/me")
            assert deleted.status_code == 204
            assert client.get("/auth/me").status_code == 401

            with TestSession() as db:
                assert db.get(User, user_id) is None
                assert db.scalar(select(RefreshSession).where(RefreshSession.user_id == user_id)) is None
                assert db.scalar(select(GameAccount).where(GameAccount.id == account_id)) is None
                assert db.scalar(select(Rating).where(Rating.game_account_id == account_id)) is None
                assert db.scalar(
                    select(MatchParticipant).where(MatchParticipant.game_account_id == account_id)
                ) is None
                assert db.scalar(
                    select(MetricSnapshot).where(
                        MetricSnapshot.participant_id == owned_shared_participant_id
                    )
                ) is None
                assert db.scalar(
                    select(MetricSnapshot).where(
                        MetricSnapshot.participant_id == screenshot_participant_id
                    )
                ) is None
                assert db.get(Match, screenshot_match_id) is None
                assert db.get(Match, shared_match_id) is not None
                assert db.get(MatchParticipant, retained_participant_id) is not None
                assert db.scalar(
                    select(MetricSnapshot).where(
                        MetricSnapshot.participant_id == retained_participant_id
                    )
                ) is not None
                assert db.scalar(select(User).where(User.email == "keep-me@example.com")) is not None
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)
