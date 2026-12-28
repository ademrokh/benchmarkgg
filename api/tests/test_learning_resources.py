import asyncio
from collections.abc import Generator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.providers.base import ProviderAuthorizationError
from app.services.learning_resources import (
    LearningVideo,
    YouTubeLearningResourcesProvider,
    _learning_video,
    _search_queries,
    get_learning_resources,
)
from app.services.rate_limit import limiter
from app.services.weakness import WeaknessFocusArea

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


def _categories() -> dict[str, dict[str, Any]]:
    return {
        "mechanics": {
            "label": "Mechanics",
            "score": 20,
            "weight": 0.25,
            "estimated": False,
            "metrics": [
                {
                    "key": "headshot_pct",
                    "label": "Headshot %",
                    "value": 12,
                    "unit": "%",
                    "percentile": 20,
                    "weight": 0.35,
                }
            ],
        },
        "macro": {
            "label": "Macro",
            "score": 40,
            "weight": 0.25,
            "estimated": False,
            "metrics": [
                {
                    "key": "win_rate",
                    "label": "Win rate",
                    "value": 45,
                    "unit": "%",
                    "percentile": 40,
                    "weight": 0.2,
                }
            ],
        },
        "game_sense": {
            "label": "Game sense",
            "score": 60,
            "weight": 0.25,
            "estimated": True,
            "metrics": [
                {
                    "key": "kast_pct",
                    "label": "KAST %",
                    "value": 65,
                    "unit": "%",
                    "percentile": 60,
                    "weight": 0.4,
                }
            ],
        },
        "consistency": {
            "label": "Consistency",
            "score": 80,
            "weight": 0.25,
            "estimated": True,
            "metrics": [
                {
                    "key": "acs_stddev",
                    "label": "ACS standard deviation",
                    "value": 30,
                    "unit": "ACS",
                    "percentile": 80,
                    "weight": 0.6,
                }
            ],
        },
    }


def test_recommends_three_allowlisted_videos_per_weakness_and_caches_api_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import learning_resources

    monkeypatch.setitem(learning_resources.APPROVED_YOUTUBE_CHANNELS, "valorant", ("@allowed",))
    requests: list[httpx.Request] = []

    def youtube_response(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.params["key"] == "test-key"
        if request.url.path.endswith("/channels"):
            return httpx.Response(200, json={"items": [{"id": "allowed-channel"}]})

        query = request.url.params["q"]
        assert request.url.params["maxResults"] == "50"
        if "coaching guide" in query:
            return httpx.Response(200, json={"items": []})
        videos = [
            {
                "id": {"videoId": "not-allowed"},
                "snippet": {
                    "title": "Unapproved source",
                    "channelId": "unapproved-channel",
                    "channelTitle": "Unapproved",
                },
            },
        ] + [
            {
                "id": {"videoId": f"{index}-{len(query)}"},
                "snippet": {
                    "title": f"Video {index}",
                    "description": "Focused practice",
                    "channelId": "allowed-channel",
                    "channelTitle": "Approved Coach",
                    "publishedAt": "2026-01-01T00:00:00Z",
                },
            }
            for index in range(3)
        ]
        return httpx.Response(200, json={"items": videos})

    Base.metadata.create_all(bind=test_engine)
    db = TestSession()
    provider = YouTubeLearningResourcesProvider(
        "test-key",
        transport=httpx.MockTransport(youtube_response),
    )
    try:
        async def scenario():
            first = await get_learning_resources(
                db,
                provider,
                account_id="account-id",
                game="valorant",
                scope="valorant:all",
                categories=_categories(),
            )
            initial_request_count = len(requests)
            second = await get_learning_resources(
                db,
                provider,
                account_id="account-id",
                game="valorant",
                scope="valorant:all",
                categories=_categories(),
            )
            return first, second, initial_request_count

        first, second, initial_request_count = asyncio.run(scenario())
        assert first.status == "ready"
        assert [area.key for area in first.focus_areas] == ["mechanics", "macro", "game_sense"]
        assert all(len(area.videos) == 3 for area in first.focus_areas)
        assert all(
            video.channel_handle == "@allowed"
            and video.channel_title == "Approved Coach"
            and video.video_id != "not-allowed"
            for area in first.focus_areas
            for video in area.videos
        )
        assert second.model_dump() == first.model_dump()
        assert initial_request_count == 7
        assert len(requests) == initial_request_count
        search_queries = [
            request.url.params["q"]
            for request in requests
            if request.url.path.endswith("/search")
        ]
        assert any("headshot accuracy" in query for query in search_queries)
        assert any("round win conversion" in query for query in search_queries)
        assert any("kills assists survived traded rounds" in query for query in search_queries)
    finally:
        asyncio.run(provider.aclose())
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def test_learning_resources_route_is_authenticated_and_reports_missing_rating_data() -> None:
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    limiter.reset()
    try:
        with TestClient(app) as client:
            unauthenticated = client.get(
                "/learning-resources/valorant/accounts/missing",
                params={"scope": "valorant:all"},
            )
            assert unauthenticated.status_code == 401

            registered = client.post(
                "/auth/register",
                json={"email": "learning-resources@example.com", "password": "correct horse battery"},
            )
            assert registered.status_code == 201
            account = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "ResourcePlayer#TEST", "region": "eu"},
            )
            assert account.status_code == 201, account.text

            response = client.get(
                f"/learning-resources/valorant/accounts/{account.json()['id']}",
                params={"scope": "valorant:all"},
            )

        assert response.status_code == 200, response.text
        assert response.json()["status"] == "insufficient_data"
        assert response.json()["focus_areas"] == []
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=test_engine)


def test_provider_reports_missing_server_side_api_key() -> None:
    provider = YouTubeLearningResourcesProvider("")
    try:
        with pytest.raises(ProviderAuthorizationError, match="YOUTUBE_API_KEY"):
            asyncio.run(provider._request_json("https://www.googleapis.com/youtube/v3/search", {}))
    finally:
        asyncio.run(provider.aclose())


def test_decodes_html_escaped_apostrophes_in_search_and_video_text() -> None:
    area = WeaknessFocusArea(
        key="custom",
        label="Player&#39;s focus",
        score=20,
        weight=0.2,
        estimated=False,
        metrics=[],
    )
    query = _search_queries("league", area)[0]
    video = _learning_video(
        {
            "id": {"videoId": "video-id"},
            "snippet": {
                "channelId": "channel-id",
                "title": "Coach&#39;s Guide",
                "description": "Improve your aim&#39;s consistency.",
                "channelTitle": "Coach&#39;s Channel",
            },
        },
        channel_id="channel-id",
        handle="@coach",
    )

    assert "Player's focus" in query
    assert video is not None
    assert isinstance(video, LearningVideo)
    assert video.title == "Coach's Guide"
    assert video.description == "Improve your aim's consistency."
    assert video.channel_title == "Coach's Channel"
