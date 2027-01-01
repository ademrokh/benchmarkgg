from collections.abc import Generator

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.services.rate_limit import limiter


class ApiHarness:
    def __init__(self) -> None:
        self.engine: Engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        self.clients: list[TestClient] = []
        self.users: dict[str, dict] = {}
        self.clients_by_email: dict[str, TestClient] = {}

        def override_get_db() -> Generator[Session, None, None]:
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

    def __enter__(self) -> "ApiHarness":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        for client in self.clients:
            client.__exit__(exc_type, exc, tb)
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def register(self, email: str, password: str = "correct horse battery", role: str = "casual"):
        limiter.reset()
        client = TestClient(app)
        client.__enter__()
        response = client.post(
            "/auth/register",
            json={"email": email, "password": password, "role": role},
        )
        assert response.status_code == 201, response.text
        self.clients.append(client)
        self.users[email] = response.json()
        self.clients_by_email[email] = client
        return client, response.json()

    def client(self, email: str) -> TestClient:
        return self.clients_by_email[email]

    def user_id(self, email: str) -> str:
        return self.users[email]["id"]

    def create_org(self, owner_email: str, name: str = "Alpha Esports", slug: str | None = None):
        body: dict[str, object] = {"name": name}
        if slug is not None:
            body["slug"] = slug
        response = self.client(owner_email).post("/organizations", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    def invite_and_accept(self, owner_email: str, invitee_email: str, role: str, org_id: str | None = None):
        org_id = org_id or self.create_org(owner_email)["id"]
        created = self.client(owner_email).post(
            f"/organizations/{org_id}/invitations",
            json={"email": invitee_email, "role": role},
        )
        assert created.status_code == 201, created.text
        token = created.json()["accept_url"].split("token=", 1)[1]
        if invitee_email not in self.users:
            self.register(invitee_email)
        accepted = self.client(invitee_email).post(f"/organization-invitations/{token}/accept")
        assert accepted.status_code == 200, accepted.text
        return org_id, accepted.json(), created.json()
