# ruff: noqa: B008
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from app.core.config import RIOT_ACCOUNT_REGION, RIOT_API_KEY, RIOT_VALORANT_REGION
from app.core.deps import get_current_user
from app.models import User
from app.schemas import (
    RiotAccountResponse,
    ValorantMapStat,
    ValorantMatchListResponse,
    ValorantMatchResponse,
    ValorantPlayerResponse,
)
from app.services.riot import RiotValorantProvider

router = APIRouter(prefix="/riot/valorant", tags=["Valorant"])


def get_riot_provider() -> RiotValorantProvider:
    return RiotValorantProvider(
        api_key=RIOT_API_KEY,
        account_region=RIOT_ACCOUNT_REGION,
        match_region=RIOT_VALORANT_REGION,
    )


def map_name_from_id(map_id: str) -> str:
    if not map_id:
        return "Unknown"
    return map_id.rsplit("/", 1)[-1].replace("_", " ").replace("-", " ").title()


@router.get("/account", response_model=RiotAccountResponse)
async def get_account(
    game_name: str = Query(min_length=1, max_length=16),
    tag_line: str = Query(min_length=1, max_length=5),
    _user: User = Depends(get_current_user),
    provider: RiotValorantProvider = Depends(get_riot_provider),
) -> dict[str, Any]:
    account = await provider.get_account(game_name, tag_line)
    return {
        "puuid": account["puuid"],
        "game_name": account.get("gameName", game_name),
        "tag_line": account.get("tagLine", tag_line),
    }


@router.get("/matches/{puuid}", response_model=ValorantMatchListResponse)
async def get_match_list(
    puuid: str,
    start: int = Query(default=0, ge=0),
    count: int = Query(default=20, ge=1, le=50),
    _user: User = Depends(get_current_user),
    provider: RiotValorantProvider = Depends(get_riot_provider),
) -> dict[str, Any]:
    payload = await provider.get_match_ids(puuid, start=start, count=count)
    match_ids = payload["history"]
    return {
        "puuid": puuid,
        "start": start,
        "count": count,
        "match_ids": match_ids,
    }


@router.get("/match/{match_id}", response_model=ValorantMatchResponse)
async def get_match(
    match_id: str,
    _user: User = Depends(get_current_user),
    provider: RiotValorantProvider = Depends(get_riot_provider),
) -> dict[str, Any]:
    match = await provider.get_match(match_id)
    match_info = match.get("matchInfo", {})
    players = [
        ValorantPlayerResponse(
            puuid=player.get("puuid", ""),
            team_id=str(player.get("teamId", "")),
            character_id=player.get("characterId"),
            competitive_tier=player.get("competitiveTier"),
            account_level=player.get("accountLevel"),
        )
        for player in match.get("players", [])
        if isinstance(player, dict)
    ]
    map_id = str(match_info.get("mapId", ""))
    return {
        "match_id": str(match_info.get("matchId", match_id)),
        "map_id": map_id,
        "map_name": map_name_from_id(map_id),
        "queue_id": match_info.get("queueId"),
        "game_start_millis": match_info.get("gameStartMillis"),
        "game_length_millis": match_info.get("gameLengthMillis"),
        "players": players,
        "teams": match.get("teams", []) if isinstance(match.get("teams"), list) else [],
    }


@router.get("/stats/maps/{puuid}", response_model=list[ValorantMapStat])
async def get_map_stats(
    puuid: str,
    count: int = Query(default=20, ge=1, le=50),
    _user: User = Depends(get_current_user),
    provider: RiotValorantProvider = Depends(get_riot_provider),
) -> list[dict[str, Any]]:
    match_payload = await provider.get_match_ids(puuid, start=0, count=count)
    stats_by_map: dict[str, dict[str, Any]] = {}

    for match_id in match_payload["history"]:
        match = await provider.get_match(match_id)
        match_info = match.get("matchInfo", {})
        map_id = str(match_info.get("mapId", ""))
        player = next(
            (
                item
                for item in match.get("players", [])
                if isinstance(item, dict) and item.get("puuid") == puuid
            ),
            None,
        )
        if player is None:
            continue

        team_id = str(player.get("teamId", ""))
        team = next(
            (
                item
                for item in match.get("teams", [])
                if isinstance(item, dict) and str(item.get("teamId", "")) == team_id
            ),
            None,
        )
        if team is None:
            continue

        won = bool(team.get("won"))
        rounds_won = int(team.get("roundsWon", 0))
        rounds_played = int(team.get("roundsPlayed", 0))
        stat = stats_by_map.setdefault(
            map_id,
            {
                "map_id": map_id,
                "map_name": map_name_from_id(map_id),
                "matches": 0,
                "wins": 0,
                "losses": 0,
                "rounds_won": 0,
                "rounds_played": 0,
                "attack_rounds_played": 0,
                "attack_rounds_won": 0,
                "defense_rounds_played": 0,
                "defense_rounds_won": 0,
            },
        )
        stat["matches"] += 1
        stat["wins" if won else "losses"] += 1
        stat["rounds_won"] += rounds_won
        stat["rounds_played"] += rounds_played

    result: list[dict[str, Any]] = []
    for stat in stats_by_map.values():
        matches = stat["matches"]
        wins = stat["wins"]
        rounds_won = stat["rounds_won"]
        rounds_played = stat["rounds_played"]
        attack_played = stat["attack_rounds_played"]
        defense_played = stat["defense_rounds_played"]
        result.append(
            {
                **stat,
                "win_rate": round(wins / matches, 4) if matches else 0.0,
                "round_win_rate": round(rounds_won / rounds_played, 4) if rounds_played else 0.0,
                "attack_win_rate": (
                    round(stat["attack_rounds_won"] / attack_played, 4) if attack_played else None
                ),
                "defense_win_rate": (
                    round(stat["defense_rounds_won"] / defense_played, 4) if defense_played else None
                ),
                "side_data_available": False,
            }
        )
    return sorted(result, key=lambda item: (-item["matches"], item["map_name"]))
