import asyncio
import json

import httpx
import pytest
from app.services.scoreboard_analysis import (
    OPENROUTER_CHAT_COMPLETIONS_URL,
    OPENROUTER_MODEL,
    ScoreboardAnalysisNotConfigured,
    ScoreboardAnalysisProviderError,
    ScoreboardAnalysisRateLimited,
    ScoreboardAnalysisResponseTruncated,
    generate_scoreboard_analysis,
)


def test_openrouter_analysis_uses_anonymized_metrics_and_validates_json() -> None:
    expected = {
        "summary": "The scoreboard shows a close loss; one match is a small sample.",
        "strengths": ["You recorded several assists."],
        "focus_areas": ["Review opening duel outcomes."],
        "next_steps": ["Track first-death patterns over several matches."],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == OPENROUTER_CHAT_COMPLETIONS_URL
        assert request.headers["Authorization"] == "Bearer test-openrouter-key"
        request_body = json.loads(request.content)
        assert request_body["model"] == OPENROUTER_MODEL
        assert request_body["max_tokens"] == 1200
        assert request_body["reasoning"] == {"effort": "none", "exclude": True}
        response_format = request_body["response_format"]
        assert response_format["type"] == "json_schema"
        assert response_format["json_schema"]["strict"] is True
        user_content = request_body["messages"][1]["content"]
        assert "PrivatePlayerName" not in user_content
        assert "test-openrouter-key" not in user_content
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(expected)}}]},
            request=request,
        )

    result = asyncio.run(
        generate_scoreboard_analysis(
            {"player_stats": {"kills": 15}, "rounds_for": 10},
            api_key="test-openrouter-key",
            transport=httpx.MockTransport(handler),
        )
    )

    assert result.model_dump() == expected


def test_openrouter_analysis_requires_a_server_key() -> None:
    with pytest.raises(ScoreboardAnalysisNotConfigured):
        asyncio.run(generate_scoreboard_analysis({}, api_key=""))


def test_openrouter_rate_limit_is_reported_without_provider_details() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "quota message"}, request=request)

    with pytest.raises(ScoreboardAnalysisRateLimited):
        asyncio.run(
            generate_scoreboard_analysis(
                {},
                api_key="test-openrouter-key",
                transport=httpx.MockTransport(handler),
            )
        )


def test_openrouter_invalid_response_is_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": []}, request=request)

    with pytest.raises(ScoreboardAnalysisProviderError):
        asyncio.run(
            generate_scoreboard_analysis(
                {},
                api_key="test-openrouter-key",
                transport=httpx.MockTransport(handler),
            )
        )


def test_openrouter_provider_rejection_exposes_status_without_response_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error": "sensitive provider response"},
            request=request,
        )

    with pytest.raises(ScoreboardAnalysisProviderError) as error:
        asyncio.run(
            generate_scoreboard_analysis(
                {},
                api_key="test-openrouter-key",
                transport=httpx.MockTransport(handler),
            )
        )

    assert error.value.status_code == 400
    assert "sensitive provider response" not in str(error.value)


def test_openrouter_length_finish_reason_is_reported_as_truncated() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {"content": '{"summary":'},
                    }
                ]
            },
            request=request,
        )

    with pytest.raises(ScoreboardAnalysisResponseTruncated):
        asyncio.run(
            generate_scoreboard_analysis(
                {},
                api_key="test-openrouter-key",
                transport=httpx.MockTransport(handler),
            )
        )
