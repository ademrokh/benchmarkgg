from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Iterable

from app.games.league.schemas import (
    ChampionAggregate,
    Goal,
    Insight,
    LeagueMatchSummary,
    LeagueSummary,
    MatchupAggregate,
    RoleAggregate,
)
from app.providers.base import NormalizedMatch

ROLE_LABELS = {
    "TOP": "Top",
    "JUNGLE": "Jungle",
    "MIDDLE": "Mid",
    "BOTTOM": "ADC",
    "UTILITY": "Support",
    "OTHER": "Other",
}

ROLE_ORDER = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY", "OTHER")

MIN_MATCHUP_GAMES = 5
MAX_CHAMPION_RANKING = 5

QUEUE_LABELS = {
    "ranked": "All ranked queues",
    "ranked_solo": "Ranked Solo/Duo",
    "ranked_flex": "Ranked Flex",
    "normal": "Normal",
    "aram": "ARAM",
    "clash": "Clash",
    "arena": "Arena",
    "urf": "URF",
    "aram_mayhem": "ARAM Mayhem",
    "one_for_all": "One For All",
    "nexus_blitz": "Nexus Blitz",
    "tourney": "Tournament",
    "tutorial": "Tutorial",
    "other": "Other",
}


def role_label(role: str | None) -> str:
    key = (role or "OTHER").upper()
    return ROLE_LABELS.get(key, key.title())


def queue_label(queue: str | None) -> str:
    key = (queue or "other").lower()
    return QUEUE_LABELS.get(key, key.replace("_", " ").title())


def _pct(numerator: float, denominator: float) -> float:
    return round((numerator / denominator) * 100.0, 2) if denominator else 0.0


def _ratio(numerator: float, denominator: float) -> float:
    return round(numerator / denominator, 2) if denominator else 0.0


def match_minutes(match: NormalizedMatch) -> float:
    if match.game_duration_seconds:
        return match.game_duration_seconds / 60.0
    if match.duration_ms:
        return match.duration_ms / 1000.0 / 60.0
    return 0.0


def match_kda(match: NormalizedMatch) -> float:
    return (match.kills + match.assists) / max(match.deaths, 1)


def match_cs_per_min(match: NormalizedMatch) -> float:
    minutes = match_minutes(match)
    return match.cs / minutes if minutes else 0.0


def match_damage_per_min(match: NormalizedMatch) -> float:
    minutes = match_minutes(match)
    return match.damage / minutes if minutes else 0.0


def match_vision_per_min(match: NormalizedMatch) -> float:
    minutes = match_minutes(match)
    return match.vision_score / minutes if minutes else 0.0


def match_gold_per_min(match: NormalizedMatch) -> float:
    minutes = match_minutes(match)
    return match.gold_earned / minutes if minutes else 0.0


def match_kill_participation(match: NormalizedMatch) -> float:
    return _pct(match.kills + match.assists, match.team_kills)


def match_damage_share(match: NormalizedMatch) -> float:
    return _pct(match.damage, match.team_damage)


def filter_matches(
    matches: Iterable[NormalizedMatch],
    *,
    queue: str | None = None,
    role: str | None = None,
    champion: str | None = None,
) -> list[NormalizedMatch]:
    result = list(matches)
    if queue:
        normalized_queue = queue.lower()
        if normalized_queue == "ranked":
            result = [m for m in result if m.queue.lower() in {"ranked_solo", "ranked_flex"}]
        else:
            result = [m for m in result if m.queue.lower() == normalized_queue]
    if role:
        normalized_role = role.strip().upper()
        result = [m for m in result if (m.role or "OTHER").upper() == normalized_role]
    if champion:
        normalized_champion = champion.strip().lower()
        result = [
            m
            for m in result
            if m.character.lower() == normalized_champion
            or (m.character_id or "").lower() == normalized_champion
            or (m.champion_key or "").lower() == normalized_champion
        ]
    return result


def _totals(matches: list[NormalizedMatch]) -> dict[str, float]:
    games = len(matches)
    wins = sum(1 for m in matches if m.result == "win")
    losses = sum(1 for m in matches if m.result == "loss")
    kills = sum(m.kills for m in matches)
    deaths = sum(m.deaths for m in matches)
    assists = sum(m.assists for m in matches)
    minutes = sum(match_minutes(m) for m in matches)
    cs = sum(m.cs for m in matches)
    damage = sum(m.damage for m in matches)
    team_damage = sum(m.team_damage for m in matches)
    vision = sum(m.vision_score for m in matches)
    gold = sum(m.gold_earned for m in matches)
    team_kills = sum(m.team_kills for m in matches)
    return {
        "games": games,
        "wins": wins,
        "losses": losses,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "minutes": minutes,
        "cs": cs,
        "damage": damage,
        "team_damage": team_damage,
        "vision": vision,
        "gold": gold,
        "team_kills": team_kills,
    }


def compute_summary(matches: list[NormalizedMatch]) -> LeagueSummary:
    totals = _totals(matches)
    games = int(totals["games"])
    wins = int(totals["wins"])
    losses = int(totals["losses"])
    minutes = totals["minutes"]
    kills = int(totals["kills"])
    deaths = int(totals["deaths"])
    assists = int(totals["assists"])
    cs = int(totals["cs"])
    damage = totals["damage"]
    vision = totals["vision"]
    gold = totals["gold"]

    per_match_dpm = [match_damage_per_min(m) for m in matches]
    per_match_kda = [match_kda(m) for m in matches]

    return LeagueSummary(
        games=games,
        wins=wins,
        losses=losses,
        win_rate=_pct(wins, games),
        kills=kills,
        deaths=deaths,
        assists=assists,
        avg_kills=round(kills / games, 2) if games else 0.0,
        avg_deaths=round(deaths / games, 2) if games else 0.0,
        avg_assists=round(assists / games, 2) if games else 0.0,
        kda=_ratio(kills + assists, max(deaths, 1) if deaths or games else 0),
        kd_ratio=_ratio(kills, deaths),
        total_damage=round(damage, 2),
        damage_per_game=round(damage / games, 2) if games else 0.0,
        damage_per_min=round(damage / minutes, 2) if minutes else 0.0,
        damage_share=_pct(damage, totals["team_damage"]),
        cs_total=cs,
        cs_per_game=round(cs / games, 2) if games else 0.0,
        cs_per_min=round(cs / minutes, 2) if minutes else 0.0,
        vision_score=round(vision / games, 2) if games else 0.0,
        vision_score_per_min=round(vision / minutes, 2) if minutes else 0.0,
        gold_per_game=round(gold / games, 2) if games else 0.0,
        gold_per_min=round(gold / minutes, 2) if minutes else 0.0,
        kill_participation=_pct(kills + assists, totals["team_kills"]),
        avg_game_minutes=round(minutes / games, 2) if games else 0.0,
        damage_per_min_stddev=round(statistics.pstdev(per_match_dpm), 2) if games > 1 else 0.0,
        kda_stddev=round(statistics.pstdev(per_match_kda), 2) if games > 1 else 0.0,
    )


def rating_metrics_from_summary(summary: LeagueSummary) -> dict[str, float]:
    return {
        "damage_per_min": summary.damage_per_min,
        "kda": summary.kda,
        "kill_participation": summary.kill_participation,
        "cs_per_min": summary.cs_per_min,
        "gold_per_min": summary.gold_per_min,
        "vision_score_per_min": summary.vision_score_per_min,
        "vision_score": summary.vision_score,
        "damage_per_min_stddev": summary.damage_per_min_stddev,
        "deaths_per_game": summary.avg_deaths,
        "kda_stddev": summary.kda_stddev,
        "win_rate": summary.win_rate,
        "damage_share": summary.damage_share,
    }


def _bucket_metrics(matches: list[NormalizedMatch]) -> dict[str, float]:
    totals = _totals(matches)
    games = int(totals["games"])
    minutes = totals["minutes"]
    return {
        "games": games,
        "wins": int(totals["wins"]),
        "losses": int(totals["losses"]),
        "win_rate": _pct(totals["wins"], games),
        "kills": int(totals["kills"]),
        "deaths": int(totals["deaths"]),
        "assists": int(totals["assists"]),
        "kda": _ratio(totals["kills"] + totals["assists"], max(totals["deaths"], 1)),
        "kd_ratio": _ratio(totals["kills"], totals["deaths"]),
        "cs_per_min": round(totals["cs"] / minutes, 2) if minutes else 0.0,
        "cs_per_game": round(totals["cs"] / games, 2) if games else 0.0,
        "damage_per_min": round(totals["damage"] / minutes, 2) if minutes else 0.0,
        "damage_per_game": round(totals["damage"] / games, 2) if games else 0.0,
        "vision_score": round(totals["vision"] / games, 2) if games else 0.0,
        "vision_score_per_min": round(totals["vision"] / minutes, 2) if minutes else 0.0,
        "kill_participation": _pct(totals["kills"] + totals["assists"], totals["team_kills"]),
        "gold_per_min": round(totals["gold"] / minutes, 2) if minutes else 0.0,
    }


def aggregate_by_champion(matches: list[NormalizedMatch]) -> list[ChampionAggregate]:
    groups: dict[str, list[NormalizedMatch]] = defaultdict(list)
    for match in matches:
        groups[match.character or "Unknown"].append(match)
    output: list[ChampionAggregate] = []
    for champion, group in groups.items():
        bucket = _bucket_metrics(group)
        role_counts: dict[str, int] = defaultdict(int)
        for match in group:
            role_counts[(match.role or "OTHER").upper()] += 1
        primary_role = max(role_counts.items(), key=lambda item: (item[1], -ROLE_ORDER.index(item[0]) if item[0] in ROLE_ORDER else 99))[0] if role_counts else None
        output.append(
            ChampionAggregate(
                champion=champion,
                champion_id=next((m.character_id for m in group if m.character_id), None),
                champion_key=next((m.champion_key for m in group if m.champion_key), None),
                champion_icon=next((m.champion_icon for m in group if m.champion_icon), None),
                games=int(bucket["games"]),
                wins=int(bucket["wins"]),
                losses=int(bucket["losses"]),
                win_rate=float(bucket["win_rate"]),
                kills=int(bucket["kills"]),
                deaths=int(bucket["deaths"]),
                assists=int(bucket["assists"]),
                kda=float(bucket["kda"]),
                kd_ratio=float(bucket["kd_ratio"]),
                cs_per_min=float(bucket["cs_per_min"]),
                cs_per_game=float(bucket["cs_per_game"]),
                damage_per_min=float(bucket["damage_per_min"]),
                damage_per_game=float(bucket["damage_per_game"]),
                vision_score=float(bucket["vision_score"]),
                vision_score_per_min=float(bucket["vision_score_per_min"]),
                kill_participation=float(bucket["kill_participation"]),
                gold_per_min=float(bucket["gold_per_min"]),
                primary_role=primary_role,
            )
        )
    return sorted(output, key=lambda item: (-item.games, -item.win_rate, item.champion))


def aggregate_by_role(matches: list[NormalizedMatch]) -> list[RoleAggregate]:
    groups: dict[str, list[NormalizedMatch]] = defaultdict(list)
    for match in matches:
        groups[(match.role or "OTHER").upper()].append(match)
    output: list[RoleAggregate] = []
    for role, group in groups.items():
        bucket = _bucket_metrics(group)
        output.append(
            RoleAggregate(
                role=role,
                label=role_label(role),
                games=int(bucket["games"]),
                wins=int(bucket["wins"]),
                losses=int(bucket["losses"]),
                win_rate=float(bucket["win_rate"]),
                kills=int(bucket["kills"]),
                deaths=int(bucket["deaths"]),
                assists=int(bucket["assists"]),
                kda=float(bucket["kda"]),
                cs_per_min=float(bucket["cs_per_min"]),
                damage_per_min=float(bucket["damage_per_min"]),
                vision_score=float(bucket["vision_score"]),
                vision_score_per_min=float(bucket["vision_score_per_min"]),
                kill_participation=float(bucket["kill_participation"]),
                gold_per_min=float(bucket["gold_per_min"]),
            )
        )
    order = {role: index for index, role in enumerate(ROLE_ORDER)}
    return sorted(output, key=lambda item: (-item.games, order.get(item.role, 99), item.role))


def champion_rankings(
    by_champion: list[ChampionAggregate],
) -> tuple[list[ChampionAggregate], list[ChampionAggregate], list[ChampionAggregate]]:
    most_played = sorted(by_champion, key=lambda item: (-item.games, -item.win_rate, item.champion))[
        :MAX_CHAMPION_RANKING
    ]
    candidates = [item for item in by_champion if item.games >= 2]
    if not candidates:
        candidates = list(by_champion)
    ordered = sorted(candidates, key=lambda item: (-item.win_rate, -item.games, item.champion))
    if len(ordered) <= 1:
        return most_played, ordered, []
    # Partition champions so the same champion never appears in both lists.
    highest_count = min(MAX_CHAMPION_RANKING, (len(ordered) + 1) // 2)
    lowest_count = min(MAX_CHAMPION_RANKING, len(ordered) - highest_count)
    highest = ordered[:highest_count]
    lowest = list(reversed(ordered[len(ordered) - lowest_count :])) if lowest_count else []
    return most_played, highest, lowest


def aggregate_matchups(
    matches: list[NormalizedMatch],
) -> tuple[list[MatchupAggregate], dict[str, list[MatchupAggregate]], dict[str, MatchupAggregate], dict[str, MatchupAggregate]]:
    groups: dict[tuple[str, str], list[NormalizedMatch]] = defaultdict(list)
    for match in matches:
        opponent = (match.opponent_champion or "").strip()
        if not opponent or opponent.lower() == "unknown":
            continue
        role = (match.role or "OTHER").upper()
        groups[(role, opponent)].append(match)

    matchups: list[MatchupAggregate] = []
    for (role, opponent), group in groups.items():
        wins = sum(1 for m in group if m.result == "win")
        losses = sum(1 for m in group if m.result == "loss")
        games = len(group)
        kills = sum(m.kills for m in group)
        deaths = sum(m.deaths for m in group)
        assists = sum(m.assists for m in group)
        matchups.append(
            MatchupAggregate(
                opponent=opponent,
                opponent_id=next((m.opponent_champion_id for m in group if m.opponent_champion_id), None),
                opponent_key=next((m.opponent_champion_key for m in group if m.opponent_champion_key), None),
                opponent_icon=next((m.opponent_champion_icon for m in group if m.opponent_champion_icon), None),
                role=role,
                role_label=role_label(role),
                games=games,
                wins=wins,
                losses=losses,
                win_rate=_pct(wins, games),
                kda=_ratio(kills + assists, max(deaths, 1)),
            )
        )

    role_order = {role: index for index, role in enumerate(ROLE_ORDER)}
    matchups.sort(key=lambda item: (role_order.get(item.role, 99), -item.games, -item.win_rate, item.opponent))

    by_role: dict[str, list[MatchupAggregate]] = {}
    best_by_role: dict[str, MatchupAggregate] = {}
    worst_by_role: dict[str, MatchupAggregate] = {}
    for role in sorted({item.role for item in matchups}, key=lambda value: role_order.get(value, 99)):
        items = [item for item in matchups if item.role == role]
        by_role[role] = items
        eligible = [item for item in items if item.games >= MIN_MATCHUP_GAMES]
        if not eligible:
            continue
        best = max(eligible, key=lambda item: (item.win_rate, item.games, -item.losses))
        worst = min(eligible, key=lambda item: (item.win_rate, -item.games, item.losses))
        best_by_role[role] = best
        if len(eligible) > 1 and worst.opponent != best.opponent:
            worst_by_role[role] = worst
    return matchups, by_role, best_by_role, worst_by_role


def _primary_role(by_role: list[RoleAggregate]) -> str | None:
    return by_role[0].role if by_role else None


def build_insights(summary: LeagueSummary, primary_role: str | None) -> list[Insight]:
    support = primary_role == "UTILITY"
    specs = [
        {
            "key": "damage_per_min",
            "label": "Damage per minute",
            "value": summary.damage_per_min,
            "unit": "DPM",
            "good": 650.0,
            "focus": 480.0,
            "target": 650.0,
        },
        {
            "key": "cs_per_min",
            "label": "CS per minute",
            "value": summary.cs_per_min,
            "unit": "CS/M",
            "good": 1.8 if support else 7.0,
            "focus": 1.0 if support else 5.0,
            "target": 1.8 if support else 7.0,
        },
        {
            "key": "vision_score_per_min",
            "label": "Vision score per minute",
            "value": summary.vision_score_per_min,
            "unit": "VS/M",
            "good": 1.8 if support else 1.25,
            "focus": 1.0 if support else 0.75,
            "target": 2.0 if support else 1.4,
        },
        {
            "key": "kda",
            "label": "KDA",
            "value": summary.kda,
            "unit": "KDA",
            "good": 3.0,
            "focus": 2.0,
            "target": 3.0,
        },
        {
            "key": "kill_participation",
            "label": "Kill participation",
            "value": summary.kill_participation,
            "unit": "%",
            "good": 60.0,
            "focus": 45.0,
            "target": 60.0,
        },
        {
            "key": "win_rate",
            "label": "Win rate",
            "value": summary.win_rate,
            "unit": "%",
            "good": 55.0,
            "focus": 45.0,
            "target": 55.0,
        },
    ]

    insights: list[Insight] = []
    for spec in specs:
        value = float(spec["value"])
        good = float(spec["good"])
        focus = float(spec["focus"])
        target = float(spec["target"])
        if value >= good:
            status = "strength"
        elif value < focus:
            status = "focus"
        else:
            status = "watch"
        progress = max(0.0, min(100.0, round((value / target) * 100.0, 1))) if target else 0.0

        key = str(spec["key"])
        if key == "damage_per_min":
            message = f"You deal {value:.0f} damage per minute."
            if status == "focus":
                advice = "Look for one extra trade window before each objective and buy damage components earlier."
            elif status == "strength":
                advice = "Your damage is a real win condition — keep positioning behind your engage to stay alive while dealing it."
            else:
                advice = "Convert more lane prio into poke and objective fights to push past 650 DPM."
        elif key == "cs_per_min":
            if support:
                message = f"You average {value:.2f} CS per minute as a support."
                advice = "CS is less important in support; focus on spellthief stacks, vision, and roaming timers instead."
            else:
                message = f"You average {value:.2f} CS per minute."
                if status == "focus":
                    advice = "Practice last-hitting under tower for 10 minutes before queuing and catch side waves between objectives."
                elif status == "strength":
                    advice = "Your farming is a strength — use the gold lead to force plates and early objectives."
                else:
                    advice = "Aim for 7+ CS/min by clearing a side wave before rotating to every fight."
        elif key == "vision_score_per_min":
            message = f"Your vision score is {value:.2f} per minute ({summary.vision_score:.0f} per game)."
            if status == "focus":
                advice = "Buy a control ward on every recall and ward river entrances 30-45 seconds before objectives."
            elif status == "strength":
                advice = "Vision is a strength — call out enemy jungle positions and turn your vision into picks."
            else:
                advice = "Swap your trinket on cooldown and aim for 1.4+ vision score per minute."
        elif key == "kda":
            message = f"Your KDA is {value:.2f} across {summary.games} games."
            if status == "focus":
                advice = "Track the enemy jungler and avoid fighting without vision; trading your life for one kill is rarely worth it."
            elif status == "strength":
                advice = "You stay alive well — use that discipline to contest objectives with your team."
            else:
                advice = "Cut avoidable deaths after laning phase by shadowing your support or jungler."
        elif key == "kill_participation":
            message = f"You take part in {value:.0f}% of your team's kills."
            if status == "focus":
                advice = "Push your wave before fights start and rotate toward your jungler's skirmishes."
            elif status == "strength":
                advice = "Your map presence is strong — keep syncing your recalls with objective timers."
            else:
                advice = "Look at the minimap every few seconds and move toward fights that start within one screen of your lane."
        else:
            message = f"You have won {summary.wins} of {summary.games} games ({value:.0f}%)."
            if status == "focus":
                advice = "Review your losses for repeatable mistakes and stick to your highest win-rate champions while rebuilding form."
            elif status == "strength":
                advice = "Keep playing your best champions and roles — your current formula is working."
            else:
                advice = "Volume is fine; focus on fixing one metric at a time to turn close games into wins."

        insights.append(
            Insight(
                key=key,
                label=str(spec["label"]),
                status=status,
                value=round(value, 2),
                unit=str(spec["unit"]),
                target=target,
                progress=progress,
                message=message,
                advice=advice,
            )
        )
    return insights


def split_insights(insights: list[Insight]) -> tuple[list[Insight], list[Insight], list[Goal]]:
    strengths = sorted([item for item in insights if item.status == "strength"], key=lambda item: -item.progress)[:3]
    focus_areas = sorted([item for item in insights if item.status == "focus"], key=lambda item: item.progress)[:3]
    watch = sorted([item for item in insights if item.status == "watch"], key=lambda item: item.progress)
    plan_items = list(focus_areas)
    for item in watch:
        if len(plan_items) >= 3:
            break
        plan_items.append(item)
    improvement_plan = [
        Goal(
            key=item.key,
            label=item.label,
            current=item.value,
            target=item.target,
            unit=item.unit,
            action=item.advice,
        )
        for item in plan_items[:3]
    ]
    return strengths, focus_areas, improvement_plan


def build_match_summaries(matches: list[NormalizedMatch]) -> list[LeagueMatchSummary]:
    ordered = sorted(matches, key=lambda m: m.played_at, reverse=True)
    return [
        LeagueMatchSummary(
            match_id=m.external_id,
            played_at=m.played_at,
            queue=m.queue or "other",
            queue_label=queue_label(m.queue),
            champion=m.character or "Unknown",
            champion_id=m.character_id,
            champion_key=m.champion_key,
            champion_icon=m.champion_icon,
            role=(m.role or "OTHER").upper(),
            role_label=role_label(m.role),
            opponent=m.opponent_champion,
            opponent_id=m.opponent_champion_id,
            opponent_key=m.opponent_champion_key,
            opponent_icon=m.opponent_champion_icon,
            result=m.result,
            kills=m.kills,
            deaths=m.deaths,
            assists=m.assists,
            kda=round(match_kda(m), 2),
            cs=m.cs,
            cs_per_min=round(match_cs_per_min(m), 2),
            damage=round(m.damage, 2),
            damage_per_min=round(match_damage_per_min(m), 2),
            damage_share=round(match_damage_share(m), 2),
            vision_score=m.vision_score,
            vision_score_per_min=round(match_vision_per_min(m), 2),
            kill_participation=round(match_kill_participation(m), 2),
            gold_earned=m.gold_earned,
            gold_per_min=round(match_gold_per_min(m), 2),
            duration_seconds=m.game_duration_seconds
            or (int(m.duration_ms / 1000) if m.duration_ms else 0),
        )
        for m in ordered
    ]


def participant_metric_values(match: NormalizedMatch) -> dict[str, float]:
    return {
        "kills": float(match.kills),
        "deaths": float(match.deaths),
        "assists": float(match.assists),
        "cs_per_min": round(match_cs_per_min(match), 2),
        "damage_per_min": round(match_damage_per_min(match), 2),
        "damage": float(match.damage),
        "vision_score": float(match.vision_score),
        "vision_score_per_min": round(match_vision_per_min(match), 2),
        "kda": round(match_kda(match), 2),
        "kill_participation": round(match_kill_participation(match), 2),
        "gold_per_min": round(match_gold_per_min(match), 2),
    }
