"""Shared explainable rating engine.

Both game configs (Valorant now, League from Dev B) pass a dictionary with the
same shape into :func:`compute_rating`. Every category score stores the exact
metrics, percentiles and weights that produced it.
"""

from __future__ import annotations

from typing import Any


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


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


def compute_rating(metrics: dict[str, float], config: dict[str, Any]) -> dict[str, Any]:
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
            percentile = percentile_from_points(
                raw_value,
                defn.get("points") or [],
                defn.get("direction", "higher"),
            )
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
        "version": config.get("version", "v1"),
        "source": config.get("source", "configured_reference"),
        "benchmark_note": config.get("benchmark_note", ""),
        "overall": overall,
        "formula": "overall = sum(category.score * category.weight) / sum(category.weight)",
        "categories": categories_out,
        "explanation": (
            f"Overall {overall} = "
            + " + ".join(
                f"{category['label']} {category['score']} x {category['weight']}"
                for category in categories_out.values()
            )
        ),
    }
