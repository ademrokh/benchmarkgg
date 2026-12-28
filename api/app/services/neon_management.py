from dataclasses import dataclass
from urllib.parse import quote

import httpx

from app.core.config import NEON_API_KEY, NEON_BRANCH_ID, NEON_PROJECT_ID

NEON_API_BASE_URL = "https://console.neon.tech/api/v2"
REQUEST_TIMEOUT_SECONDS = 10.0


class NeonManagementConfigurationError(RuntimeError):
    pass


class NeonManagementError(RuntimeError):
    pass


@dataclass(frozen=True)
class NeonManagementConfig:
    project_id: str
    branch_id: str
    api_key: str


def get_neon_management_config() -> NeonManagementConfig:
    missing = [
        name
        for name, value in (
            ("NEON_PROJECT_ID", NEON_PROJECT_ID),
            ("NEON_BRANCH_ID", NEON_BRANCH_ID),
            ("NEON_API_KEY", NEON_API_KEY),
        )
        if not value
    ]
    if missing:
        raise NeonManagementConfigurationError(
            f"Neon account deletion is not configured; set {', '.join(missing)}."
        )
    return NeonManagementConfig(
        project_id=NEON_PROJECT_ID,
        branch_id=NEON_BRANCH_ID,
        api_key=NEON_API_KEY,
    )


def _headers(config: NeonManagementConfig) -> dict[str, str]:
    return {"Authorization": f"Bearer {config.api_key}", "Accept": "application/json"}


def _project_path(config: NeonManagementConfig) -> str:
    return f"/projects/{quote(config.project_id, safe='')}"


def verify_neon_management_target(config: NeonManagementConfig) -> None:
    project_path = _project_path(config)
    headers = _headers(config)
    try:
        project_response = httpx.get(
            f"{NEON_API_BASE_URL}{project_path}",
            headers=headers,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        if project_response.status_code != 200:
            raise NeonManagementError(
                f"Could not verify the configured Neon project (HTTP {project_response.status_code})."
            )
        project_body = project_response.json()
        if not isinstance(project_body, dict):
            raise NeonManagementError("Neon returned an invalid project response.")
        project = project_body.get("project")
        if not isinstance(project, dict) or project.get("id") != config.project_id:
            raise NeonManagementError("The configured Neon project ID could not be verified.")

        branch_response = httpx.get(
            f"{NEON_API_BASE_URL}{project_path}/branches/{quote(config.branch_id, safe='')}",
            headers=headers,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        if branch_response.status_code != 200:
            raise NeonManagementError(
                f"Could not verify the configured Neon branch (HTTP {branch_response.status_code})."
            )
        branch_body = branch_response.json()
        if not isinstance(branch_body, dict):
            raise NeonManagementError("Neon returned an invalid branch response.")
        branch = branch_body.get("branch")
        if (
            not isinstance(branch, dict)
            or branch.get("id") != config.branch_id
            or branch.get("project_id") != config.project_id
        ):
            raise NeonManagementError("The configured Neon branch does not belong to the configured project.")
    except httpx.HTTPError as exc:
        raise NeonManagementError("Could not verify the configured Neon project and branch.") from exc
    except ValueError as exc:
        raise NeonManagementError("Neon returned an invalid project or branch response.") from exc


def delete_neon_auth_user(config: NeonManagementConfig, user_id: str) -> None:
    path = (
        f"{_project_path(config)}/branches/{quote(config.branch_id, safe='')}"
        f"/auth/users/{quote(user_id, safe='')}"
    )
    try:
        response = httpx.delete(
            f"{NEON_API_BASE_URL}{path}",
            headers=_headers(config),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise NeonManagementError("Neon account deletion could not be reached; retry the deletion.") from exc

    if response.status_code == 404:
        verify_neon_management_target(config)
        # user_id is the verified JWT subject; the validated target plus 404 means it is absent there.
        return
    if not 200 <= response.status_code < 300:
        raise NeonManagementError(
            f"Neon account deletion failed (HTTP {response.status_code}); retry after resolving the Neon API error."
        )
