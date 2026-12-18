from fastapi.testclient import TestClient

from app.main import app


def test_delete_preflight_is_allowed_for_configured_origin() -> None:
    with TestClient(app) as client:
        response = client.options(
            "/accounts/test-account",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "DELETE",
                "Access-Control-Request-Headers": "authorization",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "DELETE" in response.headers["access-control-allow-methods"]
