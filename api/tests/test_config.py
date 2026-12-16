import os
import subprocess
import sys
from pathlib import Path

API_DIRECTORY = Path(__file__).resolve().parents[1]


def run_config_import(environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.core.config import COOKIE_SECURE, COOKIE_SAMESITE; "
            "print(COOKIE_SECURE, COOKIE_SAMESITE)",
        ],
        capture_output=True,
        check=False,
        cwd=API_DIRECTORY,
        env=environment,
        text=True,
    )


def test_production_defaults_enable_secure_cross_site_cookies() -> None:
    environment = os.environ.copy()
    environment.update(ENVIRONMENT="production", JWT_SECRET_KEY="p" * 40)
    environment.pop("COOKIE_SECURE", None)
    environment.pop("COOKIE_SAMESITE", None)

    result = run_config_import(environment)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True none"


def test_production_rejects_insecure_cross_site_cookies() -> None:
    environment = os.environ.copy()
    environment.update(
        ENVIRONMENT="production",
        JWT_SECRET_KEY="p" * 40,
        COOKIE_SECURE="false",
        COOKIE_SAMESITE="none",
    )

    result = run_config_import(environment)

    assert result.returncode != 0
    assert "COOKIE_SECURE must be true" in result.stderr