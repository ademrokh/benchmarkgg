import asyncio
import json
from pathlib import Path

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.games.valorant.metrics import (
    aggregate_by_agent,
    aggregate_by_map,
    aggregate_by_role,
    compute_summary,
    filter_matches,
    rating_metrics_from_summary,
)
from app.games.valorant.config import VALORANT_RATING_CONFIG
from app.games.valorant.provider import (
    DEFAULT_MATCHES_ACTION,
    DEFAULT_STATS_ACTION,
    OpGgValorantProvider,
    _resolve_season_uuid,
)
from app.services.rating import compute_rating

FIXTURES = Path(__file__).parent / "fixtures" / "valorant"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeProviderHttp:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str | None, str | None]] = []

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        content: str | bytes | None = None,
        params: dict | None = None,
    ) -> httpx.Response:
        action = (headers or {}).get("Next-Action")
        self.calls.append((method, url, action, content if isinstance(content, str) else None))
        if method == "GET":
            body = read_fixture("opgg_profile.html")
        elif action == DEFAULT_STATS_ACTION:
            body = read_fixture("opgg_stats_competitive.txt")
        elif action == DEFAULT_MATCHES_ACTION:
            body = read_fixture("opgg_matches_competitive.txt")
        else:
            raise AssertionError(f"Unexpected provider call: {method} {url} {action}")
        return httpx.Response(200, text=body, request=httpx.Request(method, url))

    async def aclose(self) -> None:
        return None


def test_opgg_valorant_provider_parses_real_fixtures() -> None:
    async def scenario() -> None:
        http = FakeProviderHttp()
        provider = OpGgValorantProvider(http=http)
        profile = await provider.fetch_profile("foeluvhartyuann", "vogue", use_cache=False)
        assert profile.game == "valorant"
        assert profile.provider == "opgg"
        assert profile.game_name == "foeluvhartyuann"
        assert profile.tag_line == "vogue"
        assert profile.region == "eu"
        assert profile.external_id
        assert profile.competitive_tier == 27
        assert profile.rank_name == "Radiant"
        assert profile.season_id
        assert profile.map_names
        assert profile.character_names

        stats = await provider.fetch_agent_or_champion_stats(
            "foeluvhartyuann",
            "vogue",
            season_id=profile.season_id,
            character_names=profile.character_names,
            character_roles=profile.metadata["character_roles"],
            use_cache=False,
        )
        assert stats
        assert all(item.character and item.character != item.character_id for item in stats)
        assert sum(item.games for item in stats) == 162

        matches = await provider.fetch_matches(
            "foeluvhartyuann",
            "vogue",
            limit=20,
            character_names=profile.character_names,
            map_names=profile.map_names,
            character_roles=profile.metadata["character_roles"],
            use_cache=False,
        )
        assert len(matches) == 20
        assert all(match.external_id for match in matches)
        assert all(match.character and not match.character.startswith("{") for match in matches)
        assert all(match.character_id != match.character for match in matches)
        assert all(match.map_name and match.map_name != match.map_id for match in matches)
        assert all(match.result in {"win", "loss", "draw"} for match in matches)
        assert all(match.rounds > 0 for match in matches)
        assert any(match.first_kills for match in matches)

        summary = compute_summary(matches)
        assert summary.games == 20
        assert summary.rounds > 0
        assert summary.acs > 0
        assert summary.adr > 0
        assert len(aggregate_by_agent(matches)) >= 1
        assert len(aggregate_by_map(matches)) >= 1
        assert len(aggregate_by_role(matches)) >= 1
        assert len(filter_matches(matches, agent=matches[0].character)) >= 1
        rating = compute_rating(rating_metrics_from_summary(summary), VALORANT_RATING_CONFIG)
        assert 0 <= rating["overall"] <= 100
        assert len(rating["categories"]) == 4

        actions = [call[2] for call in http.calls]
        assert DEFAULT_STATS_ACTION in actions
        assert DEFAULT_MATCHES_ACTION in actions
        stats_call = next(call for call in http.calls if call[2] == DEFAULT_STATS_ACTION)
        assert json.loads(stats_call[3] or "[]")[0]["seasonId"] == profile.season_id

    asyncio.run(scenario())


def test_resolve_season_uuid_handles_unranked_profile_without_tier_history() -> None:
    raw_profile = {"seasonId": 1344, "tierHistories": [{"id": 1340, "seasonId": "old-season-uuid"}]}
    meta = {
        "seasons": [
            {"id": 1340, "seasonId": "old-season-uuid"},
            {"id": 1344, "seasonId": "active-season-uuid", "isActive": True},
        ]
    }
    assert _resolve_season_uuid(raw_profile, meta) == "active-season-uuid"

    assert (
        _resolve_season_uuid({"seasonId": 1344, "tierHistories": []}, {"seasons": [{"id": 1344, "seasonId": "from-meta"}]})
        == "from-meta"
    )
    assert _resolve_season_uuid({"seasonId": 999, "tierHistories": [{"id": 999, "seasonId": "from-history"}]}, {}) == "from-history"


def test_opgg_valorant_provider_uses_database_cache() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    async def scenario() -> None:
        http = FakeProviderHttp()
        provider = OpGgValorantProvider(http=http)
        with SessionLocal() as db:
            first = await provider.fetch_profile("foeluvhartyuann", "vogue", db=db)
            call_count = len(http.calls)
            second = await provider.fetch_profile("foeluvhartyuann", "vogue", db=db)
            assert len(http.calls) == call_count
            assert second.external_id == first.external_id

            matches_first = await provider.fetch_matches(
                "foeluvhartyuann",
                "vogue",
                character_names=first.character_names,
                map_names=first.map_names,
                db=db,
            )
            calls_after_matches = len(http.calls)
            matches_second = await provider.fetch_matches(
                "foeluvhartyuann",
                "vogue",
                character_names=first.character_names,
                map_names=first.map_names,
                db=db,
            )
            assert len(http.calls) == calls_after_matches
            assert len(matches_second) == len(matches_first) == 20

    asyncio.run(scenario())
