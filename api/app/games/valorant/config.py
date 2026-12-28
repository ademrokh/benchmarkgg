"""Valorant rating configuration (single source of truth for weights and references).

Dev B's League configuration should follow the same shape so the shared rating
engine in ``app.services.rating`` can score both games without game-specific code.
Reference points are transparent baseline estimates, not empirically measured
rank distributions; replace them with stored ``Benchmark`` rows as data arrives.
"""

from __future__ import annotations

VALORANT_RATING_CONFIG = {
    "game": "valorant",
    "version": "personal-v1",
    "source": "account_personal_history",
    "benchmark_note": (
        "Scores compare the latest 5 eligible matches with earlier rolling 5-match windows from the same "
        "account and queue. These are personal percentiles, not population percentiles, and are not "
        "comparable across accounts."
    ),
    "categories": {
        "mechanics": {
            "label": "Mechanics",
            "weight": 0.25,
            "estimated": False,
            "description": "Aiming and duel output from headshot rate, ACS, and kill/death ratio.",
            "metrics": [
                {
                    "key": "headshot_pct",
                    "label": "Headshot %",
                    "unit": "%",
                    "weight": 0.35,
                    "direction": "higher",
                    "points": [[5, 2], [12, 20], [20, 50], [28, 75], [35, 90], [45, 99]],
                },
                {
                    "key": "acs",
                    "label": "Average Combat Score",
                    "unit": "ACS",
                    "weight": 0.35,
                    "direction": "higher",
                    "points": [[80, 2], [140, 20], [200, 50], [260, 80], [320, 95], [400, 99]],
                },
                {
                    "key": "kd_ratio",
                    "label": "K/D ratio",
                    "unit": "ratio",
                    "weight": 0.30,
                    "direction": "higher",
                    "points": [[0.4, 2], [0.7, 20], [1.0, 50], [1.3, 78], [1.6, 93], [2.2, 99]],
                },
            ],
        },
        "macro": {
            "label": "Macro",
            "weight": 0.25,
            "estimated": False,
            "description": "Round impact and objective play from win rate, KAST, damage, and participation.",
            "metrics": [
                {
                    "key": "win_rate",
                    "label": "Win rate",
                    "unit": "%",
                    "weight": 0.20,
                    "direction": "higher",
                    "points": [[35, 5], [45, 25], [50, 50], [55, 75], [65, 95]],
                },
                {
                    "key": "kast_pct",
                    "label": "KAST %",
                    "unit": "%",
                    "weight": 0.30,
                    "direction": "higher",
                    "points": [[50, 5], [62, 25], [70, 50], [78, 80], [85, 95]],
                },
                {
                    "key": "damage_per_round",
                    "label": "Damage per round",
                    "unit": "ADR",
                    "weight": 0.30,
                    "direction": "higher",
                    "points": [[80, 2], [110, 20], [140, 50], [170, 80], [210, 96]],
                },
                {
                    "key": "kill_participation",
                    "label": "Kill participation",
                    "unit": "%",
                    "weight": 0.20,
                    "direction": "higher",
                    "points": [[40, 10], [55, 35], [68, 60], [78, 82], [90, 97]],
                },
            ],
        },
        "game_sense": {
            "label": "Game sense",
            "weight": 0.25,
            "estimated": True,
            "description": (
                "Estimated from first-contact outcomes and round survival proxies; "
                "no timeline or positional data is used in v1."
            ),
            "metrics": [
                {
                    "key": "first_kill_death_ratio",
                    "label": "First-kill / first-death ratio",
                    "unit": "ratio",
                    "weight": 0.40,
                    "direction": "higher",
                    "points": [[0.3, 5], [0.6, 25], [1.0, 55], [1.4, 80], [2.0, 96]],
                },
                {
                    "key": "first_kill_share",
                    "label": "First-kill share of kills",
                    "unit": "%",
                    "weight": 0.20,
                    "direction": "higher",
                    "points": [[5, 10], [10, 35], [16, 60], [22, 82], [30, 96]],
                },
                {
                    "key": "kast_pct",
                    "label": "KAST %",
                    "unit": "%",
                    "weight": 0.40,
                    "direction": "higher",
                    "points": [[50, 5], [62, 25], [70, 50], [78, 80], [85, 95]],
                },
            ],
        },
        "consistency": {
            "label": "Consistency",
            "weight": 0.25,
            "estimated": True,
            "description": (
                "Estimated from variance of match ACS and KDA across the analysed matches."
            ),
            "metrics": [
                {
                    "key": "acs_stddev",
                    "label": "ACS standard deviation (lower is better)",
                    "unit": "ACS",
                    "weight": 0.60,
                    "direction": "lower",
                    "points": [[30, 2], [50, 15], [75, 35], [100, 55], [140, 80], [200, 95]],
                },
                {
                    "key": "kda_stddev",
                    "label": "KDA standard deviation (lower is better)",
                    "unit": "ratio",
                    "weight": 0.40,
                    "direction": "lower",
                    "points": [[0.2, 2], [0.4, 15], [0.7, 40], [1.0, 65], [1.5, 88], [2.2, 98]],
                },
            ],
        },
    },
}
