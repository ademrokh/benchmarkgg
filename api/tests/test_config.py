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


def run_valorant_provider_import(environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.core.config import VALORANT_PROVIDER; print(VALORANT_PROVIDER)",
        ],
        capture_output=True,
        check=False,
        cwd=API_DIRECTORY,
        env=environment,
        text=True,
    )


def run_neon_config_import(environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.core.config import NEON_AUTH_JWKS_URL; "
            "print(NEON_AUTH_JWKS_URL)",
        ],
        capture_output=True,
        check=False,
        cwd=API_DIRECTORY,
        env=environment,
        text=True,
    )


def test_valorant_provider_defaults_to_henrik() -> None:
    environment = os.environ.copy()
    environment.pop("VALORANT_PROVIDER", None)

    result = run_valorant_provider_import(environment)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "henrik"


def test_valorant_provider_rejects_non_henrik_sources() -> None:
    environment = os.environ.copy()
    for source in ("unknown", "opgg", "riot"):
        environment["VALORANT_PROVIDER"] = source

        result = run_valorant_provider_import(environment)

        assert result.returncode != 0
        assert "VALORANT_PROVIDER must be 'henrik'; Riot Valorant and op.gg are disabled." in result.stderr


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


def test_empty_neon_jwks_url_falls_back_to_auth_base_url() -> None:
    environment = os.environ.copy()
    environment.update(
        AUTH_PROVIDER="neon",
        NEON_AUTH_BASE_URL="https://example.neonauth.test/neondb/auth",
        NEON_AUTH_JWKS_URL="",
        JWT_SECRET_KEY="p" * 40,
    )

    result = run_neon_config_import(environment)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == (
        "https://example.neonauth.test/neondb/auth/.well-known/jwks.json"
    )