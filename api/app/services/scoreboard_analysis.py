from __future__ import annotations

import json
import math

import httpx
from pydantic import ValidationError

from app.core.config import OPENROUTER_API_KEY, OPENROUTER_MODEL
from app.games.valorant.schemas import ScoreboardAnalysisContent
from app.models import Match, MatchParticipant

OPENROUTER_CHAT_COMPLETIONS_URL = "https://openrouter.ai/api/v1/chat/completions"
ANALYSIS_METRICS = (
    "kills",
    "deaths",
    "assists",
    "acs",
    "adr",
    "headshot_pct",
    "kast_pct",
    "first_kills",
    "first_deaths",
    "trades",
    "plants",
    "defuses",
    "multi_kills",
)


class ScoreboardAnalysisNotConfigured(Exception):
    pass


class ScoreboardAnalysisRateLimited(Exception):
    pass


class ScoreboardAnalysisProviderError(Exception):
    def __init__(self, status_code: int | None = None) -> None:
        self.status_code = status_code
        super().__init__(status_code)


class ScoreboardAnalysisResponseTruncated(Exception):
    pass


class InvalidScoreboardAnalysisContext(Exception):
    pass


def build_scoreboard_analysis_context(
    match: Match,
    participants: list[MatchParticipant],
    *,
    account_id: str,
) -> dict[str, object]:
    raw_match = match.raw_json
    if not isinstance(raw_match, dict):
        raise InvalidScoreboardAnalysisContext("The saved scoreboard does not contain valid match data.")

    team_a_rounds = raw_match.get("team_a_rounds")
    team_b_rounds = raw_match.get("team_b_rounds")
    if (
        isinstance(team_a_rounds, bool)
        or not isinstance(team_a_rounds, int)
        or isinstance(team_b_rounds, bool)
        or not isinstance(team_b_rounds, int)
    ):
        raise InvalidScoreboardAnalysisContext("The saved scoreboard is missing its round score.")

    tracked_participants = [
        participant
        for participant in participants
        if participant.game_account_id == account_id and participant.is_tracked
    ]
    if len(tracked_participants) != 1:
        raise InvalidScoreboardAnalysisContext("The saved scoreboard is missing the tracked player.")

    tracked = tracked_participants[0]
    if tracked.team not in {"team_a", "team_b"}:
        raise InvalidScoreboardAnalysisContext("The saved scoreboard has an invalid tracked-player team.")

    tracked_stats = _numeric_stats(tracked)
    if not tracked_stats:
        raise InvalidScoreboardAnalysisContext(
            "The saved scoreboard does not contain analyzable player stats."
        )

    opposing_team = "team_b" if tracked.team == "team_a" else "team_a"
    rounds_by_team = {"team_a": team_a_rounds, "team_b": team_b_rounds}
    team_stats: dict[str, list[dict[str, int | float]]] = {
        "team_a": [],
        "team_b": [],
    }
    for participant in participants:
        if participant.team in team_stats:
            team_stats[participant.team].append(_numeric_stats(participant))

    return {
        "result": tracked.result if tracked.result in {"win", "loss", "draw"} else "unknown",
        "rounds_for": rounds_by_team[tracked.team],
        "rounds_against": rounds_by_team[opposing_team],
        "player_stats": tracked_stats,
        "team_average": _average_stats(team_stats[tracked.team]),
        "opponent_average": _average_stats(team_stats[opposing_team]),
    }


def _numeric_stats(participant: MatchParticipant) -> dict[str, int | float]:
    raw_stats = participant.stats_json
    if not isinstance(raw_stats, dict):
        return {}
    return {
        metric: value
        for metric in ANALYSIS_METRICS
        if (value := _finite_number(raw_stats.get(metric))) is not None
    }


def _finite_number(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return value


def _average_stats(
    stats_rows: list[dict[str, int | float]],
) -> dict[str, float | None]:
    averages: dict[str, float | None] = {}
    for metric in ANALYSIS_METRICS:
        values = [stats[metric] for stats in stats_rows if metric in stats]
        averages[metric] = round(sum(values) / len(values), 2) if values else None
    return averages


async def generate_scoreboard_analysis(
    context: dict[str, object],
    *,
    api_key: str = OPENROUTER_API_KEY,
    model: str = OPENROUTER_MODEL,
    transport: httpx.AsyncBaseTransport | None = None,
) -> ScoreboardAnalysisContent:
    if not api_key:
        raise ScoreboardAnalysisNotConfigured

    messages = [
        {
            "role": "system",
            "content": (
                "You are a concise Valorant performance coach. Use only the supplied numeric "
                "scoreboard evidence and state that one match is a small sample. Do not infer "
                "a player's role, intent, or causes from the stats. Give practical, respectful "
                "advice without overstating certainty. Return only the requested JSON: no "
                "analysis, scratch work, calculations, or draft. Keep the summary to two short "
                "sentences. Include at most three items in each list, with each item at most "
                "20 words. Mention only the most useful evidence; do not repeat every metric."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(context, separators=(",", ":"), allow_nan=False),
        },
    ]
    try:
        async with httpx.AsyncClient(timeout=40.0, transport=transport) as client:
            response = await client.post(
                OPENROUTER_CHAT_COMPLETIONS_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": 1200,
                    "temperature": 0.2,
                    "reasoning": {"effort": "none", "exclude": True},
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": "valorant_scoreboard_analysis",
                            "strict": True,
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "summary": {
                                        "type": "string",
                                        "minLength": 1,
                                        "maxLength": 500,
                                    },
                                    "strengths": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "maxItems": 3,
                                    },
                                    "focus_areas": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "minItems": 1,
                                        "maxItems": 3,
                                    },
                                    "next_steps": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "minItems": 1,
                                        "maxItems": 3,
                                    },
                                },
                                "required": [
                                    "summary",
                                    "strengths",
                                    "focus_areas",
                                    "next_steps",
                                ],
                                "additionalProperties": False,
                            },
                        },
                    },
                },
            )
    except httpx.RequestError as exc:
        raise ScoreboardAnalysisProviderError from exc

    if response.status_code == 429:
        raise ScoreboardAnalysisRateLimited
    if response.status_code in {401, 403}:
        raise ScoreboardAnalysisProviderError(response.status_code)
    if response.is_error:
        raise ScoreboardAnalysisProviderError(response.status_code)

    try:
        response_body = response.json()
    except ValueError as exc:
        raise ScoreboardAnalysisProviderError from exc

    try:
        choice = response_body["choices"][0]
        if not isinstance(choice, dict):
            raise TypeError("OpenRouter returned an invalid choice.")
        if choice.get("finish_reason") == "length":
            raise ScoreboardAnalysisResponseTruncated
        content = choice["message"]["content"]
        if not isinstance(content, str):
            raise TypeError("OpenRouter returned a non-text response.")
        return ScoreboardAnalysisContent.model_validate_json(content)
    except ScoreboardAnalysisResponseTruncated:
        raise
    except (IndexError, KeyError, TypeError, ValidationError, ValueError) as exc:
        raise ScoreboardAnalysisProviderError from exc
