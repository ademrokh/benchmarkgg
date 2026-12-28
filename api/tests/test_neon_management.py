import httpx
import pytest

from app.services import neon_management
from app.services.neon_management import NeonManagementConfig, NeonManagementError


@pytest.mark.parametrize(
    ("name", "missing"),
    [
        ("NEON_PROJECT_ID", "NEON_PROJECT_ID"),
        ("NEON_BRANCH_ID", "NEON_BRANCH_ID"),
        ("NEON_API_KEY", "NEON_API_KEY"),
    ],
)
def test_management_config_requires_each_setting(monkeypatch, name, missing) -> None:
    for setting in ("NEON_PROJECT_ID", "NEON_BRANCH_ID", "NEON_API_KEY"):
        monkeypatch.setattr(neon_management, setting, f"configured-{setting}")
    monkeypatch.setattr(neon_management, name, "")

    with pytest.raises(neon_management.NeonManagementConfigurationError, match=missing):
        neon_management.get_neon_management_config()


def test_delete_404_is_accepted_only_after_project_and_branch_are_verified(monkeypatch) -> None:
    config = NeonManagementConfig("test-project", "br-test-branch", "server-secret")
    requests = []

    def fake_delete(url, *, headers, timeout):
        requests.append(("DELETE", url, headers, timeout))
        return httpx.Response(404)

    def fake_get(url, *, headers, timeout):
        requests.append(("GET", url, headers, timeout))
        if url.endswith("/projects/test-project"):
            return httpx.Response(200, json={"project": {"id": "test-project"}})
        return httpx.Response(
            200,
            json={"branch": {"id": "br-test-branch", "project_id": "test-project"}},
        )

    monkeypatch.setattr(neon_management.httpx, "delete", fake_delete)
    monkeypatch.setattr(neon_management.httpx, "get", fake_get)

    neon_management.delete_neon_auth_user(config, "verified-token-sub")

    assert requests[0][0] == "DELETE"
    assert requests[0][1].endswith("/auth/users/verified-token-sub")
    assert requests[0][2]["Authorization"] == "Bearer server-secret"
    assert [request[0] for request in requests[1:]] == ["GET", "GET"]


def test_delete_404_is_not_accepted_for_mismatched_branch(monkeypatch) -> None:
    config = NeonManagementConfig("test-project", "br-test-branch", "server-secret")
    monkeypatch.setattr(neon_management.httpx, "delete", lambda *args, **kwargs: httpx.Response(404))
    monkeypatch.setattr(
        neon_management.httpx,
        "get",
        lambda url, **kwargs: httpx.Response(
            200,
            json={"project": {"id": "test-project"}}
            if url.endswith("/projects/test-project")
            else {"branch": {"id": "br-test-branch", "project_id": "different-project"}},
        ),
    )

    with pytest.raises(NeonManagementError, match="does not belong"):
        neon_management.delete_neon_auth_user(config, "verified-token-sub")
