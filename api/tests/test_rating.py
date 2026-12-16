import pytest

from app.games.valorant.config import VALORANT_RATING_CONFIG
from app.services.rating import compute_rating, percentile_from_points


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
