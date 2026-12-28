from datetime import UTC, datetime, timedelta

import pytest

from app.games.valorant.config import VALORANT_RATING_CONFIG
from app.providers.base import NormalizedMatch
from app.services.rating import (
    InsufficientPersonalHistoryError,
    compute_personal_rating_from_matches,
    compute_rating,
    percentile_from_points,
    personal_percentile_from_history,
)


def test_percentile_interpolation_and_clamping() -> None:
    points = [[0, 0], [10, 50], [20, 100]]
    assert percentile_from_points(-5, points) == 0.0
    assert percentile_from_points(5, points) == 25.0
    assert percentile_from_points(15, points) == 75.0
    assert percentile_from_points(99, points) == 100.0


def test_percentile_lower_is_better_inverts_percentile() -> None:
    points = [[10, 20], [30, 80]]
    assert percentile_from_points(10, points, "lower") == 80.0
    assert percentile_from_points(20, points, "lower") == 50.0
    assert percentile_from_points(30, points, "lower") == 20.0


def test_percentile_rejects_missing_points_and_bad_direction() -> None:
    with pytest.raises(ValueError):
        percentile_from_points(10, [])
    with pytest.raises(ValueError):
        percentile_from_points(10, [[0, 0], [10, 100]], "sideways")


def sample_metrics() -> dict[str, float]:
    return {
        "headshot_pct": 20,
        "acs": 200,
        "kd_ratio": 1.0,
        "win_rate": 50,
        "kast_pct": 70,
        "damage_per_round": 140,
        "kill_participation": 68,
        "first_kill_death_ratio": 1.0,
        "first_kill_share": 16,
        "acs_stddev": 75,
        "kda_stddev": 0.7,
    }


def test_rating_engine_is_explainable_and_weighted() -> None:
    metrics = sample_metrics()
    result = compute_rating(metrics, VALORANT_RATING_CONFIG)
    assert 0 <= result["overall"] <= 100
    assert set(result["categories"]) == {"mechanics", "macro", "game_sense", "consistency"}

    overall_weighted = 0.0
    overall_weight = 0.0
    for key, category in result["categories"].items():
        config_category = VALORANT_RATING_CONFIG["categories"][key]
        assert category["metrics"]
        assert category["explanation"].startswith(category["label"])
        weighted_sum = 0.0
        weight_sum = 0.0
        for metric, config_metric in zip(category["metrics"], config_category["metrics"], strict=True):
            expected = percentile_from_points(
                metrics[config_metric["key"]],
                config_metric["points"],
                config_metric["direction"],
            )
            assert metric["percentile"] == expected
            assert metric["weighted_percentile"] == round(expected * metric["weight"], 2)
            weighted_sum += expected * config_metric["weight"]
            weight_sum += config_metric["weight"]
        assert category["score"] == round(weighted_sum / weight_sum, 2)
        overall_weighted += category["score"] * config_category["weight"]
        overall_weight += config_category["weight"]

    assert result["overall"] == round(overall_weighted / overall_weight, 2)
    assert result["categories"]["game_sense"]["estimated"] is True
    assert result["categories"]["mechanics"]["estimated"] is False
    assert f"Overall {result['overall']}" in result["explanation"]
    assert result["source"] == "configured_reference_estimates"


def test_rating_engine_requires_all_metrics() -> None:
    metrics = sample_metrics()
    metrics.pop("acs")
    with pytest.raises(ValueError, match="acs"):
        compute_rating(metrics, VALORANT_RATING_CONFIG)


def test_personal_percentile_uses_midrank_and_inverts_lower_is_better() -> None:
    references = [1.0, 2.0, 2.0, 4.0]
    assert personal_percentile_from_history(2.0, references) == 50.0
    assert personal_percentile_from_history(3.0, references) == 75.0
    assert personal_percentile_from_history(3.0, references, "lower") == 25.0


def test_personal_rating_compares_latest_five_to_rolling_prior_windows() -> None:
    matches = [
        NormalizedMatch(
            game="valorant",
            provider="henrik",
            external_id=f"match-{index}",
            player_ref="player",
            queue="competitive",
            map_name="Ascent",
            character="Jett",
            played_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=index),
            kills=index if index < 10 else 5,
            deaths=index if index < 10 else 5,
        )
        for index in range(15)
    ]
    config = {
        "categories": {
            "sample": {
                "label": "Sample",
                "weight": 1.0,
                "metrics": [
                    {"key": "kills", "weight": 0.5},
                    {"key": "deaths", "weight": 0.5, "direction": "lower"},
                ],
            }
        }
    }

    def metrics_for_matches(window: list[NormalizedMatch]) -> dict[str, float]:
        return {
            "kills": sum(match.kills for match in window) / len(window),
            "deaths": sum(match.deaths for match in window) / len(window),
        }

    result = compute_personal_rating_from_matches(matches, config, metrics_for_matches)
    metric_results = {metric["key"]: metric for metric in result["categories"]["sample"]["metrics"]}

    assert metric_results["kills"]["percentile"] == 58.33
    assert metric_results["deaths"]["percentile"] == 41.67
    assert result["source"] == "account_personal_history"
    assert result["version"] == "personal-v1"
    assert "latest 5 eligible matches" in result["benchmark_note"]
    assert "6 earlier rolling 5-match windows" in result["benchmark_note"]


def test_personal_rating_requires_five_current_and_ten_prior_matches() -> None:
    matches = [
        NormalizedMatch(
            game="valorant",
            provider="henrik",
            external_id=f"match-{index}",
            player_ref="player",
            queue="competitive",
            map_name="Ascent",
            character="Jett",
            played_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=index),
            kills=10,
            deaths=5,
        )
        for index in range(14)
    ]
    with pytest.raises(InsufficientPersonalHistoryError, match="at least 10 earlier matches"):
        compute_personal_rating_from_matches(
            matches,
            {"categories": {}},
            lambda window: {"kills": 10.0},
        )
