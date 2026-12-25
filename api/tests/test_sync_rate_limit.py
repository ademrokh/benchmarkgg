from base64 import urlsafe_b64encode
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.routers.league import get_league_provider
from app.routers.valorant import get_valorant_provider
from app.providers.base import PlayerProfile
import app.core.deps as auth_deps
import app.services.rate_limit as rate_limit
from app.services.rate_limit import limiter


test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture(autouse=True)
def reset_rate_limiter() -> Generator[None, None, None]:
    limiter.reset()
    yield
    limiter.reset()


def override_get_db() -> Generator[Session, None, None]:
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


class EmptyProvider:
    provider_name = "test"

    async def fetch_profile(self, game_name, tag_line, **kwargs):
        return PlayerProfile(
            game=kwargs.get("game", "test"),
            provider="test",
            game_name=game_name,
            tag_line=tag_line,
            region="eu",
            external_id="test-puuid",
            level=1,
        )

    async def fetch_matches(self, *args, **kwargs):
        return []

    async def fetch_agent_or_champion_stats(self, *args, **kwargs):
        return []

    async def aclose(self):
        return None


async def override_provider():
    yield EmptyProvider()


def _b64url(value: bytes) -> str:
    return urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _neon_token(
    private_key: Ed25519PrivateKey,
    subject: str,
    kid: str,
    *,
    iat_offset_seconds: int = 0,
) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": subject,
            "iat": now + timedelta(seconds=iat_offset_seconds),
            "exp": now + timedelta(minutes=5),
        },
        private_key,
        algorithm="EdDSA",
        headers={"kid": kid},
    )


def _request_with_bearer(token: str):
    return SimpleNamespace(
        headers={"Authorization": f"Bearer {token}"},
        cookies={},
        client=SimpleNamespace(host="203.0.113.10"),
    )


def test_neon_rate_limit_key_requires_verified_token(monkeypatch) -> None:
    signing_key = Ed25519PrivateKey.generate()
    attacker_key = Ed25519PrivateKey.generate()
    kid = "rate-limit-test-key"
    jwks = {
        "keys": [
            {
                "kty": "OKP",
                "crv": "Ed25519",
                "x": _b64url(signing_key.public_key().public_bytes_raw()),
                "kid": kid,
                "alg": "EdDSA",
                "use": "sig",
            }
        ]
    }
    monkeypatch.setattr(rate_limit, "AUTH_PROVIDER", "neon")
    monkeypatch.setattr(auth_deps, "get_neon_jwks", lambda: jwks)

    owner_id = str(uuid4())
    other_user_id = str(uuid4())
    owner_token = _neon_token(signing_key, owner_id, kid)
    future_owner_token = _neon_token(signing_key, owner_id, kid, iat_offset_seconds=3)
    other_user_token = _neon_token(signing_key, other_user_id, kid)
    forged_token = _neon_token(attacker_key, "chosen-bucket", kid)

    assert rate_limit.get_authenticated_user_key(_request_with_bearer(owner_token)) == f"user:{owner_id}"
    assert rate_limit.get_authenticated_user_key(_request_with_bearer(future_owner_token)) == f"user:{owner_id}"
    assert rate_limit.get_authenticated_user_key(_request_with_bearer(other_user_token)) == f"user:{other_user_id}"
    assert rate_limit.get_authenticated_user_key(_request_with_bearer(forged_token)) == "ip:203.0.113.10"


def register(client: TestClient, email: str) -> None:
    response = client.post(
        "/auth/register",
        json={"email": email, "password": "correct horse battery"},
    )
    assert response.status_code == 201, response.text


def test_sync_is_limited_per_user_for_valorant_and_league() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_valorant_provider] = override_provider
    app.dependency_overrides[get_league_provider] = override_provider

    try:
        with TestClient(app) as client:
            register(client, "sync-owner@example.com")
            valorant_account = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "Owner#EU1", "region": "eu"},
            )
            assert valorant_account.status_code == 201
            valorant_id = valorant_account.json()["id"]

            league_account = client.post(
                "/accounts",
                json={"game": "league", "riot_id": "Owner#EUW", "region": "euw"},
            )
            assert league_account.status_code == 201

            for _ in range(5):
                response = client.post(
                    f"/valorant/accounts/{valorant_id}/sync",
                    json={"queue": "competitive", "limit": 20},
                )
                assert response.status_code != 429

            limited = client.post(
                f"/valorant/accounts/{valorant_id}/sync",
                json={"queue": "competitive", "limit": 20},
            )
            assert limited.status_code == 429

            client.post("/auth/logout")
            register(client, "second-sync-user@example.com")
            second_league_account = client.post(
                "/accounts",
                json={"game": "league", "riot_id": "Second#EUW", "region": "euw"},
            )
            assert second_league_account.status_code == 201
            second_league_id = second_league_account.json()["id"]

            second_user_response = client.post(
                f"/league/accounts/{second_league_id}/sync",
                json={"queue": "all", "limit": 20},
            )
            assert second_user_response.status_code != 429

            for _ in range(4):
                response = client.post(
                    f"/league/accounts/{second_league_id}/sync",
                    json={"queue": "all", "limit": 20},
                )
                assert response.status_code != 429

            second_user_limited = client.post(
                f"/league/accounts/{second_league_id}/sync",
                json={"queue": "all", "limit": 20},
            )
            assert second_user_limited.status_code == 429
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_valorant_provider, None)
        app.dependency_overrides.pop(get_league_provider, None)
        Base.metadata.drop_all(bind=test_engine)
