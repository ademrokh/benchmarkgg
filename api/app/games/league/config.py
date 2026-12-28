"""League of Legends rating configuration.

Uses the same shape as the Valorant configuration so the shared rating engine in
``app.services.rating`` can score both games without game-specific code.
Reference points are transparent baseline estimates for casual-to-ranked play,
not empirically measured rank distributions; they can be recalibrated with
stored ``Benchmark`` rows as data arrives.
"""

from __future__ import annotations

LEAGUE_RATING_CONFIG = {
    "game": "league",
    "version": "personal-v1",
    "source": "account_personal_history",
    "benchmark_note": (
        "Scores compare the latest 5 eligible matches with earlier rolling 5-match windows from the same "
        "account and queue. These are personal percentiles, not population percentiles, and are not "
        "comparable across accounts."
    ),
    "categories": {
        "combat": {
            "label": "Combat",
            "weight": 0.30,
            "estimated": False,
            "description": "Teamfight output from damage per minute, KDA, and kill participation.",
            "metrics": [
                {
                    "key": "damage_per_min",
                    "label": "Damage per minute",
                    "unit": "DPM",
                    "weight": 0.40,
                    "direction": "higher",
                    "points": [[200, 2], [350, 20], [500, 45], [650, 72], [850, 92], [1100, 99]],
                },
                {
                    "key": "kda",
                    "label": "KDA",
                    "unit": "ratio",
                    "weight": 0.35,
                    "direction": "higher",
                    "points": [[1.0, 5], [1.8, 22], [2.5, 50], [3.3, 78], [4.5, 95]],
                },
                {
                    "key": "kill_participation",
                    "label": "Kill participation",
                    "unit": "%",
                    "weight": 0.25,
                    "direction": "higher",
                    "points": [[30, 5], [42, 25], [55, 50], [65, 75], [78, 95]],
                },
            ],
        },
        "farming": {
            "label": "Farming",
            "weight": 0.25,
            "estimated": False,
            "description": "Resource generation from creep score per minute and gold per minute.",
            "metrics": [
                {
                    "key": "cs_per_min",
                    "label": "CS per minute",
                    "unit": "CS/M",
                    "weight": 0.60,
                    "direction": "higher",
                    "points": [[3, 5], [4.5, 22], [6, 50], [7.2, 75], [8.5, 93], [10, 99]],
                },
                {
                    "key": "gold_per_min",
                    "label": "Gold per minute",
                    "unit": "GPM",
                    "weight": 0.40,
                    "direction": "higher",
                    "points": [[300, 5], [420, 25], [520, 50], [620, 75], [760, 95]],
                },
            ],
        },
        "vision": {
            "label": "Vision",
            "weight": 0.20,
            "estimated": False,
            "description": "Map awareness and ward usage from vision score per minute and per game.",
            "metrics": [
                {
                    "key": "vision_score_per_min",
                    "label": "Vision score per minute",
                    "unit": "VS/M",
                    "weight": 0.55,
                    "direction": "higher",
                    "points": [[0.35, 5], [0.6, 25], [0.9, 50], [1.25, 75], [1.8, 95]],
                },
                {
                    "key": "vision_score",
                    "label": "Vision score per game",
                    "unit": "VS",
                    "weight": 0.45,
                    "direction": "higher",
                    "points": [[8, 5], [15, 25], [25, 50], [38, 75], [60, 95]],
                },
            ],
        },
        "consistency": {
            "label": "Consistency",
            "weight": 0.15,
            "estimated": True,
            "description": (
                "Estimated from match-to-match variance in damage and KDA plus how often you die."
            ),
            "metrics": [
                {
                    "key": "damage_per_min_stddev",
                    "label": "Damage per minute standard deviation (lower is better)",
                    "unit": "DPM",
                    "weight": 0.45,
                    "direction": "lower",
                    "points": [[80, 3], [130, 18], [190, 42], [260, 68], [360, 90], [480, 98]],
                },
                {
                    "key": "deaths_per_game",
                    "label": "Deaths per game (lower is better)",
                    "unit": "deaths",
                    "weight": 0.35,
                    "direction": "lower",
                    "points": [[1.5, 5], [2.5, 25], [3.5, 50], [4.5, 72], [6, 92], [8, 99]],
                },
                {
                    "key": "kda_stddev",
                    "label": "KDA standard deviation (lower is better)",
                    "unit": "ratio",
                    "weight": 0.20,
                    "direction": "lower",
                    "points": [[0.4, 5], [0.8, 25], [1.2, 50], [1.8, 78], [2.6, 96]],
                },
            ],
        },
        "impact": {
            "label": "Impact",
            "weight": 0.10,
            "estimated": False,
            "description": "How often you convert your performance into wins and damage share.",
            "metrics": [
                {
                    "key": "win_rate",
                    "label": "Win rate",
                    "unit": "%",
                    "weight": 0.55,
                    "direction": "higher",
                    "points": [[35, 5], [45, 25], [50, 50], [55, 75], [65, 95]],
                },
                {
                    "key": "damage_share",
                    "label": "Share of team damage",
                    "unit": "%",
                    "weight": 0.45,
                    "direction": "higher",
                    "points": [[14, 5], [19, 25], [24, 50], [29, 75], [36, 95]],
                },
            ],
        },
    },
}
