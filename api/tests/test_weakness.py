from app.services.weakness import build_weakness_response


def _categories() -> dict[str, dict[str, object]]:
    return {
        "combat": {
            "label": "Combat",
            "score": 72.0,
            "weight": 0.3,
            "estimated": True,
            "metrics": [
                {
                    "key": "kda",
                    "label": "KDA",
                    "value": 2.4,
                    "unit": "",
                    "percentile": 68.0,
                    "weight": 0.5,
                }
            ],
        },
        "farming": {
            "label": "Farming",
            "score": 29.0,
            "weight": 0.2,
            "estimated": True,
            "metrics": [
                {
                    "key": "cs_per_min",
                    "label": "CS/min",
                    "value": 5.2,
                    "unit": "CS/M",
                    "percentile": 31.0,
                    "weight": 0.6,
                }
            ],
        },
        "vision": {
            "label": "Vision",
            "score": 41.0,
            "weight": 0.2,
            "estimated": False,
            "metrics": [
                {
                    "key": "vision_score",
                    "label": "Vision score",
                    "value": 21.0,
                    "unit": "",
                    "percentile": 44.0,
                    "weight": 0.7,
                }
            ],
        },
        "impact": {
            "label": "Impact",
            "score": 55.0,
            "weight": 0.3,
            "estimated": True,
            "metrics": [
                {
                    "key": "kill_participation",
                    "label": "Kill participation",
                    "value": 48.0,
                    "unit": "%",
                    "percentile": 55.0,
                    "weight": 0.4,
                }
            ],
        },
    }


def test_builds_three_weakest_focus_areas_from_rating_data() -> None:
    categories = _categories()
    response = build_weakness_response(
        account_id="account-id",
        game="league",
        scope="league:all",
        categories=categories,
    )

    assert response.status == "ready"
    assert [area.key for area in response.focus_areas] == ["farming", "vision", "impact"]
    assert len(response.focus_areas) == 3
    for area in response.focus_areas:
        original = categories[area.key]
        assert area.label == original["label"]
        assert area.score == original["score"]
        assert area.weight == original["weight"]
        assert area.estimated == original["estimated"]
        for metric in area.metrics:
            original_metric = original["metrics"][0]
            assert metric.key == original_metric["key"]
            assert metric.label == original_metric["label"]
            assert metric.value == original_metric["value"]
            assert metric.unit == original_metric["unit"]
            assert metric.percentile == original_metric["percentile"]
            assert metric.weight == original_metric["weight"]


def test_returns_explicit_insufficient_data_for_too_few_or_incomplete_categories() -> None:
    categories = _categories()
    too_few = build_weakness_response(
        account_id="account-id",
        game="valorant",
        scope="valorant:all",
        categories=dict(list(categories.items())[:2]),
    )
    incomplete = build_weakness_response(
        account_id="account-id",
        game="valorant",
        scope="valorant:all",
        categories={**categories, "impact": {"label": "Impact"}},
    )
    no_data = build_weakness_response(
        account_id="account-id",
        game="valorant",
        scope="valorant:all",
        categories=None,
    )

    for response in (too_few, incomplete, no_data):
        assert response.status == "insufficient_data"
        assert response.focus_areas == []
        assert response.message
