import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect

API_ROOT = Path(__file__).resolve().parents[1]


def _run_alembic(database_url: str, *args: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    env["DATABASE_URL_UNPOOLED"] = database_url
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"{args} failed:\n{result.stdout}\n{result.stderr}"


def test_alembic_upgrade_and_downgrade_round_trip(tmp_path: Path) -> None:
    database_url = f"sqlite:///{(tmp_path / 'migrations.db').as_posix()}"

    _run_alembic(database_url, "upgrade", "head")
    engine = create_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {
            "organizations",
            "organization_memberships",
            "organization_invitations",
            "organization_member_game_accounts",
            "organization_events",
            "organization_event_participants",
            "member_availability",
            "vod_reviews",
            "vod_comments",
        }.issubset(tables)
    finally:
        engine.dispose()

    _run_alembic(database_url, "downgrade", "0004_account_profiles")
    engine = create_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert "users" in tables
        assert "organizations" not in tables
        assert "organization_memberships" not in tables
        assert "organization_events" not in tables
        assert "member_availability" not in tables
        assert "vod_reviews" not in tables
        assert "vod_comments" not in tables
    finally:
        engine.dispose()

    _run_alembic(database_url, "upgrade", "head")
    engine = create_engine(database_url)
    try:
        assert "vod_comments" in inspect(engine).get_table_names()
    finally:
        engine.dispose()
