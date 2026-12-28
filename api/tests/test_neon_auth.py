from base64 import urlsafe_b64encode
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.core.deps as deps
from app.core.database import Base


def raw_urlsafe(value: bytes) -> str:
    return urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def create_neon_token(*, iat_offset_seconds: int = 0) -> tuple[str, dict, str]:
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes_raw()
    kid = "test-neon-key"
    user_id = str(uuid4())
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": user_id,
            "email": "neon@example.com",
            "role": "authenticated",
            "emailVerified": True,
            "iat": now + timedelta(seconds=iat_offset_seconds),
            "exp": now + timedelta(minutes=10),
        },
        private_key,
        algorithm="EdDSA",
        headers={"kid": kid},
    )
    jwks = {
        "keys": [
            {
                "kty": "OKP",
                "crv": "Ed25519",
                "x": raw_urlsafe(public_key),
                "kid": kid,
                "alg": "EdDSA",
                "use": "sig",
            }
        ]
    }
    return token, jwks, user_id


def test_neon_bearer_token_materializes_application_user(monkeypatch) -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    token, jwks, user_id = create_neon_token()
    monkeypatch.setattr(deps, "AUTH_PROVIDER", "neon")
    monkeypatch.setattr(deps, "get_neon_jwks", lambda: jwks)

    with SessionLocal() as db:
        class Request:
            headers = {"Authorization": f"Bearer {token}"}

        user = deps.get_neon_current_user(Request(), db)

        assert user.id == user_id
        assert user.email == "neon@example.com"
        assert user.role == "casual"
        assert user.email_verified is True

    Base.metadata.drop_all(bind=engine)


def test_neon_bearer_token_accepts_small_future_iat_clock_skew(monkeypatch) -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    token, jwks, user_id = create_neon_token(iat_offset_seconds=3)
    monkeypatch.setattr(deps, "AUTH_PROVIDER", "neon")
    monkeypatch.setattr(deps, "get_neon_jwks", lambda: jwks)

    with SessionLocal() as db:
        class Request:
            headers = {"Authorization": f"Bearer {token}"}

        user = deps.get_neon_current_user(Request(), db)
        assert user.id == user_id

    Base.metadata.drop_all(bind=engine)


def test_auth_me_accepts_neon_bearer_token(monkeypatch) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    token, jwks, user_id = create_neon_token()
    monkeypatch.setattr(deps, "AUTH_PROVIDER", "neon")
    monkeypatch.setattr(deps, "get_neon_jwks", lambda: jwks)

    def override_get_db():
        with SessionLocal() as db:
            yield db

    from app.core.database import get_db
    from app.main import app

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 200
        assert response.json()["id"] == user_id
        assert response.json()["email"] == "neon@example.com"
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)


def test_neon_bearer_token_reconciles_existing_user_by_email(monkeypatch) -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    token, jwks, neon_user_id = create_neon_token()
    legacy_user_id = str(uuid4())
    from app.models import User

    with SessionLocal() as db:
        db.add(
            User(
                id=legacy_user_id,
                email="neon@example.com",
                password_hash="legacy-hash",
                role="pro",
                email_verified=False,
            )
        )
        db.commit()

    monkeypatch.setattr(deps, "AUTH_PROVIDER", "neon")
    monkeypatch.setattr(deps, "get_neon_jwks", lambda: jwks)

    with SessionLocal() as db:
        class Request:
            headers = {"Authorization": f"Bearer {token}"}

        user = deps.get_neon_current_user(Request(), db)

        assert user.id == legacy_user_id
        assert user.id != neon_user_id
        assert user.email == "neon@example.com"
        assert user.role == "pro"

    Base.metadata.drop_all(bind=engine)


def test_neon_bearer_token_requires_authorization_header(monkeypatch) -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    monkeypatch.setattr(deps, "AUTH_PROVIDER", "neon")

    with SessionLocal() as db:
        class Request:
            headers = {}

        try:
            deps.get_neon_current_user(Request(), db)
            raise AssertionError("Missing bearer token unexpectedly passed authentication")
        except HTTPException as exc:
            assert exc.status_code == 401

    Base.metadata.drop_all(bind=engine)


def test_deleted_neon_identity_cannot_be_materialized_again(monkeypatch) -> None:
    from app.models import DeletedNeonIdentity, User

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    token, jwks, user_id = create_neon_token()
    subject_hash = sha256(user_id.encode("utf-8")).hexdigest()
    monkeypatch.setattr(deps, "AUTH_PROVIDER", "neon")
    monkeypatch.setattr(deps, "get_neon_jwks", lambda: jwks)

    with SessionLocal() as db:
        db.add(DeletedNeonIdentity(subject_hash=subject_hash))
        db.commit()

        class Request:
            headers = {"Authorization": f"Bearer {token}"}
            state = SimpleNamespace()

        try:
            deps.get_neon_current_user(Request(), db)
            raise AssertionError("A deleted Neon identity unexpectedly resolved to an application user")
        except HTTPException as exc:
            assert exc.status_code == 410
        assert db.get(User, user_id) is None

    Base.metadata.drop_all(bind=engine)


def test_deleting_neon_user_records_identity_tombstone(monkeypatch) -> None:
    import app.routers.auth as auth_router
    from app.core.database import get_db
    from app.main import app
    from app.models import DeletedNeonIdentity
    from app.services.neon_management import NeonManagementConfig

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    token, jwks, user_id = create_neon_token()
    subject_hash = sha256(user_id.encode("utf-8")).hexdigest()
    monkeypatch.setattr(deps, "AUTH_PROVIDER", "neon")
    monkeypatch.setattr(deps, "get_neon_jwks", lambda: jwks)
    deleted_user_ids = []
    management_config = NeonManagementConfig("test-project", "br-test-branch", "test-api-key")
    monkeypatch.setattr(auth_router, "get_neon_management_config", lambda: management_config)
    monkeypatch.setattr(auth_router, "verify_neon_management_target", lambda config: None)
    monkeypatch.setattr(
        auth_router,
        "delete_neon_auth_user",
        lambda config, neon_user_id: deleted_user_ids.append(neon_user_id),
    )

    def override_get_db():
        with SessionLocal() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            headers = {"Authorization": f"Bearer {token}"}
            deleted = client.request(
                "DELETE",
                "/auth/me",
                headers=headers,
                json={"user_id": "untrusted-client-id"},
            )
            assert deleted.status_code == 204
            assert client.get("/auth/me", headers=headers).status_code == 410

        with SessionLocal() as db:
            assert db.get(DeletedNeonIdentity, subject_hash) is not None
        assert deleted_user_ids == [user_id]
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)


def test_neon_delete_can_retry_after_management_api_failure(monkeypatch) -> None:
    import app.routers.auth as auth_router
    from app.core.database import get_db
    from app.main import app
    from app.models import DeletedNeonIdentity, User
    from app.services.neon_management import NeonManagementConfig, NeonManagementError

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    token, jwks, user_id = create_neon_token()
    subject_hash = sha256(user_id.encode("utf-8")).hexdigest()
    monkeypatch.setattr(deps, "AUTH_PROVIDER", "neon")
    monkeypatch.setattr(deps, "get_neon_jwks", lambda: jwks)
    management_config = NeonManagementConfig("test-project", "br-test-branch", "test-api-key")
    monkeypatch.setattr(auth_router, "get_neon_management_config", lambda: management_config)
    monkeypatch.setattr(auth_router, "verify_neon_management_target", lambda config: None)
    attempts = []

    def delete_neon_user(config, neon_user_id):
        attempts.append(neon_user_id)
        if len(attempts) == 1:
            raise NeonManagementError("temporary test failure")

    monkeypatch.setattr(auth_router, "delete_neon_auth_user", delete_neon_user)

    def override_get_db():
        with SessionLocal() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            headers = {"Authorization": f"Bearer {token}"}
            failed = client.delete("/auth/me", headers=headers)
            assert failed.status_code == 502

            with SessionLocal() as db:
                assert db.get(User, user_id) is None
                assert db.get(DeletedNeonIdentity, subject_hash) is not None

            retried = client.delete("/auth/me", headers=headers)
            assert retried.status_code == 204
            assert attempts == [user_id, user_id]
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)


def test_missing_neon_management_config_prevents_app_data_deletion(monkeypatch) -> None:
    import app.routers.auth as auth_router
    from app.core.database import get_db
    from app.main import app
    from app.models import DeletedNeonIdentity, User
    from app.services.neon_management import NeonManagementConfigurationError

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    token, jwks, user_id = create_neon_token()
    subject_hash = sha256(user_id.encode("utf-8")).hexdigest()
    monkeypatch.setattr(deps, "AUTH_PROVIDER", "neon")
    monkeypatch.setattr(deps, "get_neon_jwks", lambda: jwks)

    def missing_config():
        raise NeonManagementConfigurationError("missing Neon management configuration")

    monkeypatch.setattr(auth_router, "get_neon_management_config", missing_config)
    def unexpected_target_check(config):
        raise AssertionError("target check ran without configuration")

    monkeypatch.setattr(auth_router, "verify_neon_management_target", unexpected_target_check)

    def override_get_db():
        with SessionLocal() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.delete("/auth/me", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 503
        with SessionLocal() as db:
            assert db.get(User, user_id) is not None
            assert db.get(DeletedNeonIdentity, subject_hash) is None
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)
