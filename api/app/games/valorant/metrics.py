from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Iterable
from datetime import date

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


def _metric_available(match: NormalizedMatch, metric: str) -> bool:
    if match.provider.lower() != "screenshot":
        return True
    return metric in getattr(match, "available_metrics", [])


def _available_matches(matches: list[NormalizedMatch], metric: str) -> list[NormalizedMatch]:
    return [match for match in matches if _metric_available(match, metric)]


def _match_acs(match: NormalizedMatch) -> float:
    if match.provider.lower() == "screenshot":
        return float(match.acs)
    if match.rounds:
        return match.score / match.rounds
    return float(match.acs)


def _match_kda(match: NormalizedMatch) -> float:
    return (match.kills + match.assists) / max(match.deaths, 1)


def _match_hs_pct(match: NormalizedMatch) -> float:
    if match.provider.lower() == "screenshot":
        value = getattr(match, "headshot_pct", None)
        if value is not None:
            return float(value)
    shots = match.headshots + match.bodyshots + match.legshots
    return _pct(match.headshots, shots)


def _match_kast_pct(match: NormalizedMatch) -> float:
    if match.provider.lower() == "screenshot":
        value = getattr(match, "kast_pct", None)
        if value is not None:
            return float(value)
    return _pct(match.kast_rounds, match.rounds)


def _match_adr(match: NormalizedMatch) -> float:
    if match.provider.lower() == "screenshot":
        value = getattr(match, "adr", None)
        if value is not None:
            return float(value)
    return round(match.damage / match.rounds, 2) if match.rounds else 0.0


def filter_matches(
    matches: Iterable[NormalizedMatch],
    *,
    queue: str | None = None,
    agent: str | None = None,
    map_name: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[NormalizedMatch]:
    result = list(matches)
    if queue:
        normalized_queue = queue.strip().casefold()
        result = [m for m in result if m.queue.strip().casefold() == normalized_queue]
    if start_date:
        result = [m for m in result if m.played_at.date() >= start_date]
    if end_date:
        result = [m for m in result if m.played_at.date() <= end_date]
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
    acs_matches = _available_matches(matches, "acs")
    adr_matches = _available_matches(matches, "adr")
    headshot_matches = _available_matches(matches, "headshot_pct")
    kast_matches = _available_matches(matches, "kast_pct")
    first_kill_matches = _available_matches(matches, "first_kills")
    team_kill_matches = _available_matches(matches, "team_kills")
    clutch_matches = _available_matches(matches, "clutches")
    acs_rounds = sum(match.rounds for match in acs_matches)
    adr_rounds = sum(match.rounds for match in adr_matches)
    acs_score = sum(
        _match_acs(match) * match.rounds
        if match.provider.lower() == "screenshot"
        else match.score
        for match in acs_matches
    )
    adr_damage = sum(
        _match_adr(match) * match.rounds
        if match.provider.lower() == "screenshot"
        else match.damage
        for match in adr_matches
    )
    acs = (
        round(acs_score / acs_rounds, 2)
        if acs_rounds
        else round(sum(_match_acs(match) for match in acs_matches) / len(acs_matches), 2)
        if acs_matches
        else None
    )
    adr = (
        round(adr_damage / adr_rounds, 2)
        if adr_rounds
        else round(sum(_match_adr(match) for match in adr_matches) / len(adr_matches), 2)
        if adr_matches
        else None
    )
    provider_headshot_matches = [
        match for match in headshot_matches if match.provider.lower() != "screenshot"
    ]
    if headshot_matches and not provider_headshot_matches:
        headshot_rounds = sum(match.rounds for match in headshot_matches)
        headshot_pct = (
            round(sum(_match_hs_pct(match) * match.rounds for match in headshot_matches) / headshot_rounds, 2)
            if headshot_rounds
            else None
        )
    elif provider_headshot_matches:
        headshots = sum(match.headshots for match in provider_headshot_matches)
        bodyshots = sum(match.bodyshots for match in provider_headshot_matches)
        legshots = sum(match.legshots for match in provider_headshot_matches)
        headshot_pct = _pct(headshots, headshots + bodyshots + legshots)
    else:
        headshot_pct = None
    provider_kast_matches = [match for match in kast_matches if match.provider.lower() != "screenshot"]
    if kast_matches and not provider_kast_matches:
        kast_rounds = sum(match.rounds for match in kast_matches)
        kast_pct = (
            round(sum(_match_kast_pct(match) * match.rounds for match in kast_matches) / kast_rounds, 2)
            if kast_rounds
            else None
        )
    elif provider_kast_matches:
        provider_rounds = sum(match.rounds for match in provider_kast_matches)
        kast_rounds = sum(match.kast_rounds for match in provider_kast_matches)
        kast_pct = _pct(kast_rounds, provider_rounds)
    else:
        kast_pct = None
    first_kills = sum(match.first_kills for match in first_kill_matches)
    first_trade_matches = [
        match
        for match in matches
        if _metric_available(match, "first_kills") and _metric_available(match, "first_deaths")
    ]
    first_trade_kills = sum(match.first_kills for match in first_trade_matches)
    first_trade_deaths = sum(match.first_deaths for match in first_trade_matches)
    team_kills = sum(match.team_kills for match in team_kill_matches)
    clutches = sum(match.clutches for match in clutch_matches)
    clutch_rounds = sum(match.rounds for match in clutch_matches)

    per_match_acs = [_match_acs(match) for match in acs_matches]
    per_match_kda = [_match_kda(m) for m in matches]

    return ValorantSummary(
        games=games,
        wins=wins,
        losses=losses,
        draws=draws,
        win_rate=_pct(wins, games),
        rounds=rounds,
        acs=acs,
        adr=adr,
        kd_ratio=_ratio(kills, deaths),
        kda=_ratio(kills + assists, deaths),
        headshot_pct=headshot_pct,
        kast_pct=kast_pct,
        kill_participation=(
            _pct(sum(match.kills + match.assists for match in team_kill_matches), team_kills)
            if team_kill_matches
            else None
        ),
        first_kill_death_ratio=(
            _ratio(first_trade_kills, first_trade_deaths)
            if first_trade_matches
            else None
        ),
        first_kill_share=(
            _pct(first_kills, sum(match.kills for match in first_kill_matches))
            if first_kill_matches
            else None
        ),
        clutch_rate=_pct(clutches, clutch_rounds) if clutch_matches else None,
        acs_stddev=(
            round(statistics.pstdev(per_match_acs), 2)
            if len(per_match_acs) > 1
            else 0.0
            if per_match_acs
            else None
        ),
        kda_stddev=round(statistics.pstdev(per_match_kda), 2) if games > 1 else 0.0,
    )


def rating_metrics_from_summary(summary: ValorantSummary) -> dict[str, float]:
    metrics = {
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
    available = {key: value for key, value in metrics.items() if value is not None}
    if len(available) != len(metrics):
        missing = sorted(set(metrics) - set(available))
        raise ValueError(f"Cannot calculate a Valorant rating without these measured metrics: {', '.join(missing)}.")
    return {key: float(value) for key, value in available.items()}


def _bucket_metrics(matches: list[NormalizedMatch]) -> dict[str, float | int | None]:
    games = len(matches)
    wins = sum(1 for m in matches if m.result == "win")
    losses = sum(1 for m in matches if m.result == "loss")
    draws = sum(1 for m in matches if m.result == "draw")
    rounds = sum(m.rounds for m in matches)
    kills = sum(m.kills for m in matches)
    deaths = sum(m.deaths for m in matches)
    assists = sum(m.assists for m in matches)
    acs_matches = _available_matches(matches, "acs")
    adr_matches = _available_matches(matches, "adr")
    acs_rounds = sum(match.rounds for match in acs_matches)
    adr_rounds = sum(match.rounds for match in adr_matches)
    acs_score = sum(
        _match_acs(match) * match.rounds
        if match.provider.lower() == "screenshot"
        else match.score
        for match in acs_matches
    )
    adr_damage = sum(
        _match_adr(match) * match.rounds
        if match.provider.lower() == "screenshot"
        else match.damage
        for match in adr_matches
    )
    acs = (
        round(acs_score / acs_rounds, 2)
        if acs_rounds
        else round(sum(_match_acs(match) for match in acs_matches) / len(acs_matches), 2)
        if acs_matches
        else None
    )
    adr = (
        round(adr_damage / adr_rounds, 2)
        if adr_rounds
        else round(sum(_match_adr(match) for match in adr_matches) / len(adr_matches), 2)
        if adr_matches
        else None
    )
    headshot_matches = _available_matches(matches, "headshot_pct")
    provider_headshot_matches = [
        match for match in headshot_matches if match.provider.lower() != "screenshot"
    ]
    if headshot_matches and not provider_headshot_matches:
        headshot_rounds = sum(match.rounds for match in headshot_matches)
        headshot_pct = (
            round(sum(_match_hs_pct(match) * match.rounds for match in headshot_matches) / headshot_rounds, 2)
            if headshot_rounds
            else None
        )
    elif provider_headshot_matches:
        headshots = sum(match.headshots for match in provider_headshot_matches)
        bodyshots = sum(match.bodyshots for match in provider_headshot_matches)
        legshots = sum(match.legshots for match in provider_headshot_matches)
        headshot_pct = _pct(headshots, headshots + bodyshots + legshots)
    else:
        headshot_pct = None
    return {
        "games": games,
        "wins": wins,
        "losses": losses,
        "draws": draws,
        "rounds": rounds,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "acs": acs,
        "kd_ratio": _ratio(kills, deaths),
        "kda": _ratio(kills + assists, deaths),
        "adr": adr,
        "headshot_pct": headshot_pct,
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
                acs=float(bucket["acs"]) if bucket["acs"] is not None else None,
                kd_ratio=float(bucket["kd_ratio"]),
                kda=float(bucket["kda"]),
                adr=float(bucket["adr"]) if bucket["adr"] is not None else None,
                headshot_pct=(
                    float(bucket["headshot_pct"]) if bucket["headshot_pct"] is not None else None
                ),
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
        side_totals = {
            "attack_rounds_won": 0,
            "attack_rounds_played": 0,
            "defense_rounds_won": 0,
            "defense_rounds_played": 0,
            "side_games": 0,
        }
        for match in group:
            match_side_totals = _map_side_round_totals(match)
            if match_side_totals is None:
                continue
            side_totals["side_games"] += 1
            for key, value in match_side_totals.items():
                side_totals[key] += value
        output.append(
            MapAggregate(
                map_name=map_name,
                games=int(bucket["games"]),
                wins=int(bucket["wins"]),
                losses=int(bucket["losses"]),
                win_rate=float(bucket["win_rate"]),
                acs=float(bucket["acs"]) if bucket["acs"] is not None else None,
                kd_ratio=float(bucket["kd_ratio"]),
                adr=float(bucket["adr"]) if bucket["adr"] is not None else None,
                rounds=int(bucket["rounds"]),
                attack_rounds_won=side_totals["attack_rounds_won"],
                attack_rounds_played=side_totals["attack_rounds_played"],
                attack_win_rate=(
                    _pct(
                        side_totals["attack_rounds_won"],
                        side_totals["attack_rounds_played"],
                    )
                    if side_totals["attack_rounds_played"]
                    else None
                ),
                defense_rounds_won=side_totals["defense_rounds_won"],
                defense_rounds_played=side_totals["defense_rounds_played"],
                defense_win_rate=(
                    _pct(
                        side_totals["defense_rounds_won"],
                        side_totals["defense_rounds_played"],
                    )
                    if side_totals["defense_rounds_played"]
                    else None
                ),
                side_games=side_totals["side_games"],
            )
        )
    return sorted(output, key=lambda item: (-item.games, item.map_name))


def _map_side_round_totals(match: NormalizedMatch) -> dict[str, int] | None:
    rounds = match.raw.get("rounds")
    teams = match.raw.get("teams")
    tracked_team = (match.team_id or "").strip().casefold()
    if (
        not isinstance(rounds, list)
        or not rounds
        or not isinstance(teams, list)
        or not tracked_team
        or match.rounds <= 0
    ):
        return None

    team_ids = {
        str(team.get("team_id") or "").strip().casefold()
        for team in teams
        if isinstance(team, dict) and team.get("team_id")
    }
    if len(team_ids) != 2 or tracked_team not in team_ids:
        return None

    totals = {
        "attack_rounds_won": 0,
        "attack_rounds_played": 0,
        "defense_rounds_won": 0,
        "defense_rounds_played": 0,
    }
    seen_round_ids: set[int] = set()
    opposite_side = {"attacker": "defender", "defender": "attacker"}
    for round_data in rounds:
        if not isinstance(round_data, dict):
            return None
        round_id = round_data.get("id")
        winning_team = str(round_data.get("winning_team") or "").strip().casefold()
        winning_role = str(round_data.get("winning_team_role") or "").strip().casefold()
        if (
            isinstance(round_id, bool)
            or not isinstance(round_id, int)
            or round_id in seen_round_ids
            or winning_team not in team_ids
            or winning_role not in opposite_side
        ):
            return None
        seen_round_ids.add(round_id)

        tracked_team_won = winning_team == tracked_team
        tracked_side = (
            winning_role
            if tracked_team_won
            else opposite_side[winning_role]
        )
        side_key = "attack" if tracked_side == "attacker" else "defense"
        totals[f"{side_key}_rounds_played"] += 1
        if tracked_team_won:
            totals[f"{side_key}_rounds_won"] += 1

    if (
        len(seen_round_ids) < match.rounds
        or max(seen_round_ids) - min(seen_round_ids) + 1 != len(seen_round_ids)
    ):
        return None
    return totals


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
                acs=float(bucket["acs"]) if bucket["acs"] is not None else None,
                kd_ratio=float(bucket["kd_ratio"]),
                adr=float(bucket["adr"]) if bucket["adr"] is not None else None,
            )
        )
    return sorted(output, key=lambda item: (-item.games, item.role))


def build_match_summaries(matches: list[NormalizedMatch]) -> list[MatchSummary]:
    ordered = sorted(matches, key=lambda m: m.played_at, reverse=True)
    return [
        MatchSummary(
            match_id=m.external_id,
            provider=m.provider,
            played_at=m.played_at,
            queue=m.queue,
            map_name=m.map_name,
            agent=m.character,
            result=m.result,
            kills=m.kills,
            deaths=m.deaths,
            assists=m.assists,
            acs=round(_match_acs(m), 2) if _metric_available(m, "acs") else None,
            adr=_match_adr(m) if _metric_available(m, "adr") else None,
            performance_score=getattr(m, "performance_score", None),
            source_format=getattr(m, "source_format", None),
            damage=round(m.damage, 2) if _metric_available(m, "damage") else None,
            rounds=m.rounds,
            headshot_pct=_match_hs_pct(m) if _metric_available(m, "headshot_pct") else None,
            first_kills=m.first_kills if _metric_available(m, "first_kills") else None,
            first_deaths=m.first_deaths if _metric_available(m, "first_deaths") else None,
            kast_pct=_match_kast_pct(m) if _metric_available(m, "kast_pct") else None,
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
