from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Iterable

from app.games.valorant.schemas import (
    AgentAggregate,
    MapAggregate,
    MatchSummary,
    RoleAggregate,
    ValorantSummary,
)
from app.providers.base import NormalizedMatch


def _pct(numerator: float, denominator: float) -> float:
    return round((numerator / denominator) * 100.0, 2) if denominator else 0.0


def _ratio(numerator: float, denominator: float) -> float:
    return round(numerator / denominator, 2) if denominator else 0.0


def _match_acs(match: NormalizedMatch) -> float:
    if match.rounds:
        return match.score / match.rounds
    return float(match.acs)


def _match_kda(match: NormalizedMatch) -> float:
    return (match.kills + match.assists) / max(match.deaths, 1)


def _match_hs_pct(match: NormalizedMatch) -> float:
    shots = match.headshots + match.bodyshots + match.legshots
    return _pct(match.headshots, shots)


def _match_kast_pct(match: NormalizedMatch) -> float:
    return _pct(match.kast_rounds, match.rounds)


def _match_adr(match: NormalizedMatch) -> float:
    return round(match.damage / match.rounds, 2) if match.rounds else 0.0


def filter_matches(
    matches: Iterable[NormalizedMatch],
    *,
    queue: str | None = None,
    agent: str | None = None,
    map_name: str | None = None,
) -> list[NormalizedMatch]:
    result = list(matches)
    if queue:
        result = [m for m in result if m.queue.lower() == queue.lower()]
    if agent:
        result = [m for m in result if m.character.lower() == agent.lower()]
    if map_name:
        result = [
            m
            for m in result
            if (m.map_name or "Unknown").lower() == map_name.lower()
        ]
    return result


def compute_summary(matches: list[NormalizedMatch]) -> ValorantSummary:
    games = len(matches)
    wins = sum(1 for m in matches if m.result == "win")
    losses = sum(1 for m in matches if m.result == "loss")
    draws = sum(1 for m in matches if m.result == "draw")
    rounds = sum(m.rounds for m in matches)
    kills = sum(m.kills for m in matches)
    deaths = sum(m.deaths for m in matches)
    assists = sum(m.assists for m in matches)
    score = sum(m.score for m in matches)
    damage = sum(m.damage for m in matches)
    headshots = sum(m.headshots for m in matches)
    bodyshots = sum(m.bodyshots for m in matches)
    legshots = sum(m.legshots for m in matches)
    kast_rounds = sum(m.kast_rounds for m in matches)
    team_kills = sum(m.team_kills for m in matches)
    first_kills = sum(m.first_kills for m in matches)
    first_deaths = sum(m.first_deaths for m in matches)
    clutches = sum(m.clutches for m in matches)

    per_match_acs = [_match_acs(m) for m in matches]
    per_match_kda = [_match_kda(m) for m in matches]

    return ValorantSummary(
        games=games,
        wins=wins,
        losses=losses,
        draws=draws,
        win_rate=_pct(wins, games),
        rounds=rounds,
        acs=round(score / rounds, 2) if rounds else 0.0,
        adr=round(damage / rounds, 2) if rounds else 0.0,
        kd_ratio=_ratio(kills, deaths),
        kda=_ratio(kills + assists, deaths),
        headshot_pct=_pct(headshots, headshots + bodyshots + legshots),
        kast_pct=_pct(kast_rounds, rounds),
        kill_participation=_pct(kills + assists, team_kills),
        first_kill_death_ratio=_ratio(first_kills, first_deaths),
        first_kill_share=_pct(first_kills, kills),
        clutch_rate=_pct(clutches, rounds),
        acs_stddev=round(statistics.pstdev(per_match_acs), 2) if games > 1 else 0.0,
        kda_stddev=round(statistics.pstdev(per_match_kda), 2) if games > 1 else 0.0,
    )


def rating_metrics_from_summary(summary: ValorantSummary) -> dict[str, float]:
    return {
        "headshot_pct": summary.headshot_pct,
        "acs": summary.acs,
        "kd_ratio": summary.kd_ratio,
        "win_rate": summary.win_rate,
        "kast_pct": summary.kast_pct,
        "damage_per_round": summary.adr,
        "kill_participation": summary.kill_participation,
        "first_kill_death_ratio": summary.first_kill_death_ratio,
        "first_kill_share": summary.first_kill_share,
        "acs_stddev": summary.acs_stddev,
        "kda_stddev": summary.kda_stddev,
    }


def _bucket_metrics(matches: list[NormalizedMatch]) -> dict[str, float | int]:
    games = len(matches)
    wins = sum(1 for m in matches if m.result == "win")
    losses = sum(1 for m in matches if m.result == "loss")
    draws = sum(1 for m in matches if m.result == "draw")
    rounds = sum(m.rounds for m in matches)
    kills = sum(m.kills for m in matches)
    deaths = sum(m.deaths for m in matches)
    assists = sum(m.assists for m in matches)
    score = sum(m.score for m in matches)
    damage = sum(m.damage for m in matches)
    headshots = sum(m.headshots for m in matches)
    bodyshots = sum(m.bodyshots for m in matches)
    legshots = sum(m.legshots for m in matches)
    return {
        "games": games,
        "wins": wins,
        "losses": losses,
        "draws": draws,
        "rounds": rounds,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "acs": round(score / rounds, 2) if rounds else 0.0,
        "kd_ratio": _ratio(kills, deaths),
        "kda": _ratio(kills + assists, deaths),
        "adr": round(damage / rounds, 2) if rounds else 0.0,
        "headshot_pct": _pct(headshots, headshots + bodyshots + legshots),
        "win_rate": _pct(wins, games),
    }


def aggregate_by_agent(matches: list[NormalizedMatch]) -> list[AgentAggregate]:
    groups: dict[str, list[NormalizedMatch]] = defaultdict(list)
    for match in matches:
        groups[match.character or "Unknown"].append(match)
    output: list[AgentAggregate] = []
    for agent, group in groups.items():
        bucket = _bucket_metrics(group)
        role = next((m.role for m in group if m.role), None)
        output.append(
            AgentAggregate(
                agent=agent,
                role=role,
                games=int(bucket["games"]),
                wins=int(bucket["wins"]),
                losses=int(bucket["losses"]),
                draws=int(bucket["draws"]),
                win_rate=float(bucket["win_rate"]),
                acs=float(bucket["acs"]),
                kd_ratio=float(bucket["kd_ratio"]),
                kda=float(bucket["kda"]),
                adr=float(bucket["adr"]),
                headshot_pct=float(bucket["headshot_pct"]),
                kills=int(bucket["kills"]),
                deaths=int(bucket["deaths"]),
                assists=int(bucket["assists"]),
                rounds=int(bucket["rounds"]),
                rps=round(int(bucket["rounds"]) / int(bucket["games"]), 2) if bucket["games"] else 0.0,
            )
        )
    return sorted(output, key=lambda item: (-item.games, item.agent))


def aggregate_by_map(matches: list[NormalizedMatch]) -> list[MapAggregate]:
    groups: dict[str, list[NormalizedMatch]] = defaultdict(list)
    for match in matches:
        groups[match.map_name or "Unknown"].append(match)
    output: list[MapAggregate] = []
    for map_name, group in groups.items():
        bucket = _bucket_metrics(group)
        output.append(
            MapAggregate(
                map_name=map_name,
                games=int(bucket["games"]),
                wins=int(bucket["wins"]),
                losses=int(bucket["losses"]),
                win_rate=float(bucket["win_rate"]),
                acs=float(bucket["acs"]),
                kd_ratio=float(bucket["kd_ratio"]),
                adr=float(bucket["adr"]),
                rounds=int(bucket["rounds"]),
            )
        )
    return sorted(output, key=lambda item: (-item.games, item.map_name))


def aggregate_by_role(matches: list[NormalizedMatch]) -> list[RoleAggregate]:
    groups: dict[str, list[NormalizedMatch]] = defaultdict(list)
    for match in matches:
        groups[match.role or "Unknown"].append(match)
    output: list[RoleAggregate] = []
    for role, group in groups.items():
        bucket = _bucket_metrics(group)
        output.append(
            RoleAggregate(
                role=role,
                games=int(bucket["games"]),
                wins=int(bucket["wins"]),
                losses=int(bucket["losses"]),
                win_rate=float(bucket["win_rate"]),
                acs=float(bucket["acs"]),
                kd_ratio=float(bucket["kd_ratio"]),
                adr=float(bucket["adr"]),
            )
        )
    return sorted(output, key=lambda item: (-item.games, item.role))


def build_match_summaries(matches: list[NormalizedMatch]) -> list[MatchSummary]:
    ordered = sorted(matches, key=lambda m: m.played_at, reverse=True)
    return [
        MatchSummary(
            match_id=m.external_id,
            played_at=m.played_at,
            queue=m.queue,
            map_name=m.map_name,
            agent=m.character,
            result=m.result,
            kills=m.kills,
            deaths=m.deaths,
            assists=m.assists,
            acs=round(_match_acs(m), 2),
            adr=_match_adr(m),
            damage=round(m.damage, 2),
            rounds=m.rounds,
            headshot_pct=_match_hs_pct(m),
            first_kills=m.first_kills,
            first_deaths=m.first_deaths,
            kast_pct=_match_kast_pct(m),
        )
        for m in ordered
    ]


def participant_metric_values(match: NormalizedMatch) -> dict[str, float]:
    return {
        "kills": float(match.kills),
        "deaths": float(match.deaths),
        "assists": float(match.assists),
        "acs": round(_match_acs(match), 2),
        "adr": _match_adr(match),
        "headshot_pct": _match_hs_pct(match),
        "kast_pct": _match_kast_pct(match),
        "first_kills": float(match.first_kills),
        "first_deaths": float(match.first_deaths),
        "damage": float(match.damage),
    }
