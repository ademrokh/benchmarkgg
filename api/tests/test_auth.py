from collections.abc import Generator
import logging
import re

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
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
