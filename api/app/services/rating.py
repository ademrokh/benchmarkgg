"""Shared explainable rating engine.

Both game configs (Valorant now, League from Dev B) pass a dictionary with the
same shape into :func:`compute_rating`. Every category score stores the exact
metrics, percentiles and weights that produced it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.providers.base import NormalizedMatch


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


PERSONAL_SCORE_MATCHES = 5
MIN_PERSONAL_BASELINE_MATCHES = 10
MAX_PERSONAL_BASELINE_MATCHES = 15
MIN_PERSONAL_BASELINE_WINDOWS = 6


class InsufficientPersonalHistoryError(ValueError):
    """Raised when an account lacks enough prior matches for a personal rating."""


def percentile_from_points(
    value: float,
    points: list[list[float]],
    direction: str = "higher",
) -> float:
    """Linearly interpolate a 0-100 percentile from ascending (value, percentile) points.

    ``direction="lower"`` means smaller metric values are better, so the
    interpolated percentile is inverted.
    """
    if not points:
        raise ValueError("Reference points are required for percentile calculation.")
    ordered = sorted((float(point[0]), float(point[1])) for point in points)
    if value <= ordered[0][0]:
        raw = ordered[0][1]
    elif value >= ordered[-1][0]:
        raw = ordered[-1][1]
    else:
        raw = ordered[-1][1]
        for (x0, y0), (x1, y1) in zip(ordered, ordered[1:]):
            if x0 <= value <= x1:
                if x1 == x0:
                    raw = y1
                else:
                    ratio = (value - x0) / (x1 - x0)
                    raw = y0 + ratio * (y1 - y0)
                break
    if direction == "lower":
        raw = 100.0 - raw
    elif direction != "higher":
        raise ValueError(f"Unsupported direction: {direction}")
    return round(_clamp(raw), 2)


def personal_percentile_from_history(
    value: float,
    reference_values: list[float],
    direction: str = "higher",
) -> float:
    if not reference_values:
        raise ValueError("Personal reference values are required for percentile calculation.")
    if direction not in {"higher", "lower"}:
        raise ValueError(f"Unsupported direction: {direction}")

    below = sum(reference < value for reference in reference_values)
    tied = sum(reference == value for reference in reference_values)
    percentile = (below + tied / 2) / len(reference_values) * 100
    if direction == "lower":
        percentile = 100 - percentile
    return round(_clamp(percentile), 2)


def compute_rating(metrics: dict[str, float], config: dict[str, Any]) -> dict[str, Any]:
    return _compute_rating(
        metrics,
        config,
        lambda definition, value: percentile_from_points(
            value,
            definition.get("points") or [],
            definition.get("direction", "higher"),
        ),
        source="configured_reference_estimates",
        version="legacy-configured-v1",
        benchmark_note="Legacy configured reference points; not an account-personal or population percentile.",
    )


def compute_personal_rating(
    metrics: dict[str, float],
    reference_windows: list[dict[str, float]],
    config: dict[str, Any],
    *,
    score_match_count: int,
    baseline_match_count: int,
) -> dict[str, Any]:
    if len(reference_windows) < MIN_PERSONAL_BASELINE_WINDOWS:
        raise InsufficientPersonalHistoryError(
            "At least 10 earlier matches with complete metrics are required for a personal rating."
        )

    def percentile(definition: dict[str, Any], value: float) -> float:
        metric_key = definition["key"]
        reference_values = [
            window[metric_key]
            for window in reference_windows
            if metric_key in window
        ]
        if len(reference_values) < MIN_PERSONAL_BASELINE_WINDOWS:
            raise InsufficientPersonalHistoryError(
                f"Not enough earlier {metric_key} measurements for a personal rating."
            )
        return personal_percentile_from_history(
            value,
            reference_values,
            definition.get("direction", "higher"),
        )

    result = _compute_rating(
        metrics,
        config,
        percentile,
        source="account_personal_history",
        version="personal-v1",
        formula=(
            "personal metric percentile = (earlier rolling windows below + 0.5 x ties) / "
            "earlier rolling windows x 100; lower-is-better metrics invert this value; "
            "category and overall scores are weighted averages"
        ),
        benchmark_note=(
            f"Personal percentile: the latest {score_match_count} eligible matches are compared "
            f"with {len(reference_windows)} earlier rolling 5-match windows drawn from "
            f"{baseline_match_count} matches in the same queue. This is not a population percentile "
            "and is not comparable across accounts."
        ),
    )
    return result


def compute_personal_rating_from_matches(
    matches: list[NormalizedMatch],
    config: dict[str, Any],
    metrics_for_matches: Callable[[list[NormalizedMatch]], dict[str, float]],
    *,
    scoring_matches: list[NormalizedMatch] | None = None,
) -> dict[str, Any]:
    ordered_matches = sorted(matches, key=lambda match: match.played_at, reverse=True)
    scoring_candidates = sorted(
        scoring_matches if scoring_matches is not None else ordered_matches,
        key=lambda match: match.played_at,
        reverse=True,
    )
    current_matches = scoring_candidates[:PERSONAL_SCORE_MATCHES]
    if len(current_matches) < PERSONAL_SCORE_MATCHES:
        raise InsufficientPersonalHistoryError(
            "At least 5 eligible matches are required for the current personal-rating window."
        )

    oldest_scored_match = current_matches[-1].played_at
    prior_matches = [
        match for match in ordered_matches if match.played_at < oldest_scored_match
    ][:MAX_PERSONAL_BASELINE_MATCHES]
    if len(prior_matches) < MIN_PERSONAL_BASELINE_MATCHES:
        raise InsufficientPersonalHistoryError(
            "A personal rating needs 5 eligible matches and at least 10 earlier matches in the same queue."
        )

    try:
        current_metrics = metrics_for_matches(current_matches)
    except ValueError as exc:
        raise InsufficientPersonalHistoryError(
            f"The latest 5 matches do not contain all required rating metrics: {exc}"
        ) from exc

    chronological_history = list(reversed(prior_matches))
    reference_windows: list[dict[str, float]] = []
    for start in range(len(chronological_history) - PERSONAL_SCORE_MATCHES + 1):
        window = chronological_history[start : start + PERSONAL_SCORE_MATCHES]
        try:
            reference_windows.append(metrics_for_matches(window))
        except ValueError:
            continue

    return compute_personal_rating(
        current_metrics,
        reference_windows,
        config,
        score_match_count=len(current_matches),
        baseline_match_count=len(prior_matches),
    )


def public_rating_config(config: dict[str, Any]) -> dict[str, Any]:
    return {
        **config,
        "categories": {
            key: {
                **category,
                "metrics": [
                    {field: value for field, value in metric.items() if field != "points"}
                    for metric in category.get("metrics", [])
                ],
            }
            for key, category in config.get("categories", {}).items()
        },
    }


def _compute_rating(
    metrics: dict[str, float],
    config: dict[str, Any],
    percentile_for: Callable[[dict[str, Any], float], float],
    *,
    source: str | None = None,
    version: str | None = None,
    formula: str | None = None,
    benchmark_note: str | None = None,
) -> dict[str, Any]:
    categories_config = config.get("categories") or {}
    if not categories_config:
        raise ValueError("Rating config must define at least one category.")

    categories_out: dict[str, Any] = {}
    overall_weight = 0.0
    overall_sum = 0.0

    for category_key, category_cfg in categories_config.items():
        metric_defs = category_cfg.get("metrics") or []
        if not metric_defs:
            raise ValueError(f"Category {category_key} has no metrics.")
        metric_weight_sum = sum(float(defn["weight"]) for defn in metric_defs)
        if metric_weight_sum <= 0:
            raise ValueError(f"Category {category_key} metric weights must be positive.")

        backing_metrics: list[dict[str, Any]] = []
        category_sum = 0.0
        for defn in metric_defs:
            metric_key = defn["key"]
            if metric_key not in metrics:
                raise ValueError(f"Missing metric {metric_key!r} required by category {category_key!r}.")
            raw_value = float(metrics[metric_key])
            weight = float(defn["weight"])
            percentile = percentile_for(defn, raw_value)
            contribution = percentile * weight
            category_sum += contribution
            backing_metrics.append(
                {
                    "key": metric_key,
                    "label": defn.get("label", metric_key),
                    "value": round(raw_value, 2),
                    "unit": defn.get("unit", ""),
                    "percentile": percentile,
                    "weight": round(weight, 4),
                    "weighted_percentile": round(contribution, 2),
                    "direction": defn.get("direction", "higher"),
                }
            )

        category_score = round(_clamp(category_sum / metric_weight_sum), 2)
        category_weight = float(category_cfg.get("weight", 1.0))
        overall_weight += category_weight
        overall_sum += category_score * category_weight
        categories_out[category_key] = {
            "label": category_cfg.get("label", category_key),
            "score": category_score,
            "weight": round(category_weight, 4),
            "weighted_contribution": round(category_score * category_weight, 2),
            "estimated": bool(category_cfg.get("estimated", False)),
            "description": category_cfg.get("description", ""),
            "explanation": (
                f"{category_cfg.get('label', category_key)} = weighted average of "
                + ", ".join(
                    f"{item['label']} ({item['value']}{item['unit']} -> P{item['percentile']}, w={item['weight']})"
                    for item in backing_metrics
                )
            ),
            "metrics": backing_metrics,
        }

    if overall_weight <= 0:
        raise ValueError("Rating category weights must sum to a positive number.")

    overall = round(_clamp(overall_sum / overall_weight), 2)
    return {
        "game": config.get("game", ""),
        "version": version or config.get("version", "v1"),
        "source": source or config.get("source", "configured_reference"),
        "benchmark_note": benchmark_note or config.get("benchmark_note", ""),
        "overall": overall,
        "formula": formula or "overall = sum(category.score * category.weight) / sum(category.weight)",
        "categories": categories_out,
        "explanation": (
            f"Overall {overall} = "
            + " + ".join(
                f"{category['label']} {category['score']} x {category['weight']}"
                for category in categories_out.values()
            )
        ),
    }
