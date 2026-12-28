from collections.abc import Generator
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app


def make_test_database() -> tuple[sessionmaker[Session], Engine]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False), engine


def test_signup_role_and_profile_preferences_persist() -> None:
    session_factory, engine = make_test_database()

    def override_get_db() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            registered = client.post(
                "/auth/register",
                json={"email": "customize@example.com", "password": "correct horse battery", "role": "pro"},
            )
            assert registered.status_code == 201
            assert registered.json()["role"] == "pro"

            profile = client.get("/auth/me")
            assert profile.status_code == 200
            assert profile.json()["theme"] == "light"
            assert profile.json()["preferred_game"] == "valorant"
            assert profile.json()["email_product_updates"] is False

            updated = client.patch(
                "/auth/me/profile",
                json={
                    "role": "casual",
                    "display_name": "  Player One  ",
                    "bio": "  Support main  ",
                    "preferred_game": "league",
                    "theme": "dark",
                    "dashboard_density": "compact",
                    "email_product_updates": True,
                },
            )

        assert updated.status_code == 200
        assert updated.json()["role"] == "casual"
        assert updated.json()["display_name"] == "Player One"
        assert updated.json()["bio"] == "Support main"
        assert updated.json()["preferred_game"] == "league"
        assert updated.json()["theme"] == "dark"
        assert updated.json()["dashboard_density"] == "compact"
        assert updated.json()["email_product_updates"] is True
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)


def test_profile_rejects_privileged_roles_and_empty_updates() -> None:
    session_factory, engine = make_test_database()

    def override_get_db() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            client.post(
                "/auth/register",
                json={"email": "role-guard@example.com", "password": "correct horse battery"},
            )
            privileged_role = client.patch("/auth/me/profile", json={"role": "coach"})
            empty_update = client.patch("/auth/me/profile", json={})

        assert privileged_role.status_code == 422
        assert empty_update.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)


def test_avatar_upload_sanitizes_image_and_account_delete_removes_it(monkeypatch) -> None:
    import app.routers.auth as auth_router
    from app.services.avatar_storage import MAX_AVATAR_BYTES, avatar_key_for_user

    session_factory, engine = make_test_database()
    uploaded: dict[str, object] = {}
    deleted: list[tuple[str, str]] = []

    def fake_put_avatar(user_id: str, image_data: bytes) -> str:
        uploaded["user_id"] = user_id
        uploaded["image"] = Image.open(BytesIO(image_data)).format
        return avatar_key_for_user(user_id)

    monkeypatch.setattr(auth_router, "put_avatar", fake_put_avatar)
    monkeypatch.setattr(auth_router, "get_avatar_url", lambda user_id, key: "https://storage.example/signed-avatar")
    monkeypatch.setattr(auth_router, "delete_avatar", lambda user_id, key: deleted.append((user_id, key)))

    def override_get_db() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            registered = client.post(
                "/auth/register",
                json={"email": "avatar@example.com", "password": "correct horse battery"},
            )
            user_id = registered.json()["id"]
            invalid_upload = client.post(
                "/auth/me/avatar",
                files={"file": ("avatar.png", b"not an image", "image/png")},
            )
            oversized_upload = client.post(
                "/auth/me/avatar",
                files={"file": ("avatar.png", b"x" * (MAX_AVATAR_BYTES + 1), "image/png")},
            )
            source = BytesIO()
            Image.new("RGB", (24, 24), color="purple").save(source, format="PNG")

            upload = client.post(
                "/auth/me/avatar",
                files={"file": ("avatar.png", source.getvalue(), "image/png")},
            )
            assert invalid_upload.status_code == 422
            assert oversized_upload.status_code == 413
            assert upload.status_code == 200
            assert upload.json()["avatar_url"] == "https://storage.example/signed-avatar"
            assert uploaded == {"user_id": user_id, "image": "WEBP"}

            deleted_account = client.delete("/auth/me")

        assert deleted_account.status_code == 204
        assert deleted == [(user_id, avatar_key_for_user(user_id))]
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)


def test_account_delete_preserves_profile_when_avatar_storage_delete_fails(monkeypatch) -> None:
    import app.routers.auth as auth_router
    from app.models import User
    from app.services.avatar_storage import AvatarStorageError, avatar_key_for_user
    from app.services.rate_limit import limiter

    session_factory, engine = make_test_database()
    limiter.reset()

    def fail_delete_avatar(user_id: str, key: str) -> None:
        raise AvatarStorageError("Storage is unavailable.")

    monkeypatch.setattr(auth_router, "delete_avatar", fail_delete_avatar)
    monkeypatch.setattr(auth_router, "get_avatar_url", lambda user_id, key: "https://storage.example/avatar")

    def override_get_db() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            registered = client.post(
                "/auth/register",
                json={"email": "avatar-delete-failure@example.com", "password": "correct horse battery"},
            )
            user_id = registered.json()["id"]
            avatar_key = avatar_key_for_user(user_id)

            with session_factory() as db:
                user = db.get(User, user_id)
                assert user is not None
                user.avatar_key = avatar_key
                db.commit()

            deletion = client.delete("/auth/me")
            profile = client.get("/auth/me")

        assert deletion.status_code == 503
        assert "account deletion was not completed" in deletion.json()["detail"]
        assert profile.status_code == 200
        with session_factory() as db:
            user = db.get(User, user_id)
            assert user is not None
            assert user.avatar_key == avatar_key
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)
        limiter.reset()
