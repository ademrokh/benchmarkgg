from collections.abc import AsyncIterator
from datetime import date
from typing import Any, Literal
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import get_db
from app.games.valorant.config import VALORANT_RATING_CONFIG
from app.games.valorant.henrik_provider import HenrikValorantProvider
from app.games.valorant.schemas import (
    SavedScoreboardEditResponse,
    SavedScoreboardMatch,
    ScoreboardAnalysisResponse,
    ScoreboardConfirmation,
    ScoreboardConfirmationResponse,
    ScoreboardExtractionResponse,
    ScoreboardPlayerRow,
    ScoreboardValidationResponse,
    ValorantMatchDetails,
    ValorantMatchKillDetails,
    ValorantMatchPlayerDetails,
    ValorantMatchTeamDetails,
    ValorantRatingResponse,
    ValorantRoundDetails,
    ValorantStatsResponse,
    ValorantSyncResponse,
)
from app.games.valorant.scoreboard import (
    InvalidScoreboardImage,
    PaddleOCRUnavailable,
    extract_scoreboard,
    get_paddle_ocr_reader,
    prepare_screenshot,
    scoreboard_validation_errors,
)
from app.games.valorant.service import (
    NoMatchDataError,
    get_valorant_rating,
    get_valorant_stats,
    sync_valorant_account,
)
from app.models import GameAccount, Match, MatchParticipant
from app.providers.base import (
    GAME_VALORANT,
    GameProvider,
    ProviderAuthorizationError,
    ProviderBlockedError,
    ProviderNotFoundError,
    ProviderUnavailableError,
)
from app.routers.accounts import get_owned_account
from app.schemas import ValorantSyncRequest
from app.services.rate_limit import limiter
from app.services.rating import public_rating_config
from app.services.scoreboard_analysis import (
    InvalidScoreboardAnalysisContext,
    ScoreboardAnalysisNotConfigured,
    ScoreboardAnalysisProviderError,
    ScoreboardAnalysisRateLimited,
    ScoreboardAnalysisResponseTruncated,
    build_scoreboard_analysis_context,
    generate_scoreboard_analysis,
)
from app.services.weakness import (
    WeaknessResponse,
    build_weakness_response,
    get_persisted_rating_categories,
)

router = APIRouter(prefix="/valorant", tags=["valorant"])


async def get_valorant_provider() -> AsyncIterator[GameProvider]:
    provider = HenrikValorantProvider()
    try:
        yield provider
    finally:
        await provider.aclose()


def _valorant_account(account: GameAccount = Depends(get_owned_account)) -> GameAccount:
    if account.game != GAME_VALORANT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This endpoint only supports linked Valorant accounts.",
        )
    return account


def _normalize_queue_filter(queue: str | None) -> str | None:
    if not queue:
        return None
    normalized = queue.strip().lower()
    if not normalized or normalized == "all":
        return None
    return normalized


def _validate_date_range(start_date: date | None, end_date: date | None) -> None:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )


def _detail_int(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _detail_player_label(
    player: Any,
    players_by_puuid: dict[str, str],
) -> str | None:
    if not isinstance(player, dict):
        return None
    name = str(player.get("name") or "").strip()
    tag = str(player.get("tag") or "").strip()
    if name:
        return f"{name}#{tag}" if tag else name
    puuid = player.get("puuid")
    return players_by_puuid.get(str(puuid), "Unknown player") if puuid else None


def _henrik_match_details(match: Match) -> ValorantMatchDetails:
    raw = match.raw_json
    if not isinstance(raw, dict):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Details are unavailable for this match.",
        )

    metadata = raw.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    raw_players = raw.get("players")
    raw_players = raw_players if isinstance(raw_players, list) else []
    players_by_puuid: dict[str, str] = {}
    for player in raw_players:
        if not isinstance(player, dict) or not player.get("puuid"):
            continue
        label = _detail_player_label(player, {})
        if label:
            players_by_puuid[str(player["puuid"])] = label

    raw_teams = raw.get("teams")
    raw_teams = raw_teams if isinstance(raw_teams, list) else []
    team_details: list[ValorantMatchTeamDetails] = []
    for team in raw_teams:
        if not isinstance(team, dict):
            continue
        rounds = team.get("rounds")
        rounds = rounds if isinstance(rounds, dict) else {}
        team_id = str(team.get("team_id") or "")
        if team_id:
            team_details.append(
                ValorantMatchTeamDetails(
                    team_id=team_id,
                    won=team.get("won") if isinstance(team.get("won"), bool) else None,
                    rounds_won=_detail_int(rounds.get("won")),
                    rounds_lost=_detail_int(rounds.get("lost")),
                )
            )

    rounds_played = sum(team.rounds_won for team in team_details)
    player_details: list[ValorantMatchPlayerDetails] = []
    for player in raw_players:
        if not isinstance(player, dict):
            continue
        stats = player.get("stats")
        stats = stats if isinstance(stats, dict) else {}
        damage_stats = stats.get("damage")
        damage_stats = damage_stats if isinstance(damage_stats, dict) else {}
        agent = player.get("agent")
        agent = agent if isinstance(agent, dict) else {}
        shots = sum(
            _detail_int(stats.get(key))
            for key in ("headshots", "bodyshots", "legshots")
        )
        score = _detail_int(stats.get("score"))
        damage = _detail_int(damage_stats.get("dealt"))
        player_details.append(
            ValorantMatchPlayerDetails(
                player_name=str(player.get("name") or "Unknown player"),
                tag_line=str(player.get("tag") or "") or None,
                team_id=str(player.get("team_id") or "") or None,
                agent=str(agent.get("name") or "Unknown"),
                kills=_detail_int(stats.get("kills")),
                deaths=_detail_int(stats.get("deaths")),
                assists=_detail_int(stats.get("assists")),
                score=score,
                acs=round(score / rounds_played, 2) if rounds_played else None,
                damage=damage,
                adr=round(damage / rounds_played, 2) if rounds_played else None,
                headshot_pct=(
                    round(_detail_int(stats.get("headshots")) / shots * 100, 2)
                    if shots
                    else None
                ),
            )
        )

    raw_kills = raw.get("kills")
    kills_by_round: dict[int, list[ValorantMatchKillDetails]] = {}
    if isinstance(raw_kills, list):
        for kill in raw_kills:
            if not isinstance(kill, dict):
                continue
            killer = _detail_player_label(kill.get("killer"), players_by_puuid)
            victim = _detail_player_label(kill.get("victim"), players_by_puuid)
            if not killer or not victim:
                continue
            round_number = _detail_int(kill.get("round"))
            assistants = kill.get("assistants")
            assistants = assistants if isinstance(assistants, list) else []
            kills_by_round.setdefault(round_number, []).append(
                ValorantMatchKillDetails(
                    killer=killer,
                    victim=victim,
                    assistants=[
                        label
                        for assistant in assistants
                        if (label := _detail_player_label(assistant, players_by_puuid))
                    ],
                )
            )

    raw_rounds = raw.get("rounds")
    raw_rounds = raw_rounds if isinstance(raw_rounds, list) else []
    round_details: list[ValorantRoundDetails] = []
    for round_data in raw_rounds:
        if not isinstance(round_data, dict):
            continue
        plant = round_data.get("plant")
        plant = plant if isinstance(plant, dict) else {}
        defuse = round_data.get("defuse")
        defuse = defuse if isinstance(defuse, dict) else {}
        first_blood = _detail_player_label(round_data.get("first_blood"), players_by_puuid)
        round_number = _detail_int(round_data.get("id"))
        round_details.append(
            ValorantRoundDetails(
                number=round_number,
                winning_team=str(round_data.get("winning_team") or "") or None,
                winning_side=str(round_data.get("winning_team_role") or "") or None,
                first_blood=first_blood,
                plant_by=_detail_player_label(plant.get("player"), players_by_puuid),
                defuse_by=_detail_player_label(defuse.get("player"), players_by_puuid),
                kills=kills_by_round.pop(round_number, []),
            )
        )
    for round_number, round_kills in sorted(kills_by_round.items()):
        round_details.append(
            ValorantRoundDetails(number=round_number, kills=round_kills)
        )
    round_details.sort(key=lambda item: item.number)

    map_data = metadata.get("map")
    map_data = map_data if isinstance(map_data, dict) else {}
    queue_data = metadata.get("queue")
    queue_data = queue_data if isinstance(queue_data, dict) else {}
    return ValorantMatchDetails(
        match_id=match.provider_id,
        map_name=str(map_data.get("name") or match.map_name or "Unknown"),
        queue=str(queue_data.get("name") or match.queue or "Unknown"),
        played_at=match.played_at,
        duration_ms=_detail_int(metadata.get("game_length_in_ms")) or None,
        patch=str(metadata.get("game_version") or "") or None,
        teams=team_details,
        players=player_details,
        rounds=round_details,
    )


def _owned_screenshot_match(
    match_id: str,
    account: GameAccount,
    db: Session,
) -> Match:
    match = db.scalar(
        select(Match)
        .join(MatchParticipant, MatchParticipant.match_id == Match.id)
        .where(
            Match.id == match_id,
            Match.game == "valorant",
            Match.source == "screenshot",
            MatchParticipant.game_account_id == account.id,
            MatchParticipant.is_tracked.is_(True),
        )
    )
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match was not found.")
    return match


def _participant_matches_scoreboard_row(
    participant: MatchParticipant,
    player: ScoreboardPlayerRow,
) -> bool:
    if (
        participant.player_ref.strip() != player.player_name.strip()
        or participant.team != player.team
        or participant.character != (player.agent or "Unknown")
    ):
        return False

    stats = participant.stats_json
    if not isinstance(stats, dict):
        return False
    for metric in (
        "acs",
        "performance_score",
        "kills",
        "deaths",
        "assists",
        "adr",
        "headshot_pct",
        "kast_pct",
        "first_kills",
        "first_deaths",
        "trades",
        "plants",
        "defuses",
        "multi_kills",
    ):
        value = getattr(player, metric)
        if value is not None and stats.get(metric) != value:
            return False
    return True


def _scoreboard_participant_stats(
    player: ScoreboardPlayerRow,
    *,
    source_format: str,
    scoreboard_index: int,
    team_a_rounds: int,
    team_b_rounds: int,
) -> dict[str, object]:
    rounds = team_a_rounds + team_b_rounds
    stats = player.model_dump(mode="json", exclude_none=True)
    stats["rounds"] = rounds
    stats["won_rounds"] = team_a_rounds if player.team == "team_a" else team_b_rounds
    stats["source_format"] = source_format
    stats["scoreboard_index"] = scoreboard_index
    stats["available_metrics"] = [
        metric
        for metric, value in (
            ("kills", player.kills),
            ("deaths", player.deaths),
            ("assists", player.assists),
            ("rounds", rounds),
            ("acs", player.acs),
            ("adr", player.adr),
            ("headshot_pct", player.headshot_pct),
            ("kast_pct", player.kast_pct),
            ("first_kills", player.first_kills),
            ("first_deaths", player.first_deaths),
        )
        if value is not None
    ]
    return stats


def _result_for_team(team: str, team_a_rounds: int, team_b_rounds: int) -> str:
    if team_a_rounds == team_b_rounds:
        return "draw"
    team_a_result = "win" if team_a_rounds > team_b_rounds else "loss"
    if team == "team_a":
        return team_a_result
    return "loss" if team_a_result == "win" else "win"


def _ordered_screenshot_participants(
    players: list[ScoreboardPlayerRow],
    participants: list[MatchParticipant],
    *,
    tracked_index: int,
    account_id: str,
) -> list[MatchParticipant]:
    if len(players) != len(participants):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The saved scoreboard roster is inconsistent and cannot be edited safely.",
        )

    ordered: list[MatchParticipant | None] = [None] * len(players)
    remaining = list(participants)
    tracked = [
        participant
        for participant in participants
        if participant.game_account_id == account_id and participant.is_tracked
    ]
    if len(tracked) != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The tracked player row cannot be matched to the saved scoreboard.",
        )

    for participant in participants:
        stats = participant.stats_json
        index = stats.get("scoreboard_index") if isinstance(stats, dict) else None
        if (
            isinstance(index, int)
            and not isinstance(index, bool)
            and 0 <= index < len(players)
            and _participant_matches_scoreboard_row(participant, players[index])
        ):
            if participant is tracked[0] and index != tracked_index:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="The tracked player row cannot be matched to the saved scoreboard.",
                )
            if ordered[index] is not None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="The saved scoreboard roster is inconsistent and cannot be edited safely.",
                )
            ordered[index] = participant
            remaining.remove(participant)

    if ordered[tracked_index] is not None and ordered[tracked_index] is not tracked[0]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The tracked player row cannot be matched to the saved scoreboard.",
        )
    if ordered[tracked_index] is None:
        if not _participant_matches_scoreboard_row(tracked[0], players[tracked_index]):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The tracked player row cannot be matched to the saved scoreboard.",
            )
        ordered[tracked_index] = tracked[0]
        if tracked[0] in remaining:
            remaining.remove(tracked[0])

    for index, player in enumerate(players):
        if ordered[index] is not None:
            continue
        candidates = [
            participant
            for participant in remaining
            if _participant_matches_scoreboard_row(participant, player)
        ]
        if not candidates:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The saved scoreboard roster is inconsistent and cannot be edited safely.",
            )
        selected = min(candidates, key=lambda participant: participant.id)
        ordered[index] = selected
        remaining.remove(selected)

    return [participant for participant in ordered if participant is not None]


def _saved_scoreboard_edit_state(
    match: Match,
    account: GameAccount,
    db: Session,
) -> tuple[dict[str, object], list[ScoreboardPlayerRow], list[MatchParticipant], int]:
    raw_match = match.raw_json
    if not isinstance(raw_match, dict) or not isinstance(raw_match.get("players"), list):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The saved scoreboard does not contain editable match data.",
        )
    try:
        players = [
            ScoreboardPlayerRow.model_validate(player)
            for player in raw_match["players"]
        ]
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The saved scoreboard contains invalid player data.",
        ) from exc

    participants = list(
        db.scalars(
            select(MatchParticipant).where(MatchParticipant.match_id == match.id)
        ).all()
    )
    tracked_participants = [
        participant
        for participant in participants
        if participant.game_account_id == account.id and participant.is_tracked
    ]
    if len(tracked_participants) != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The tracked player row cannot be matched to the saved scoreboard.",
        )

    tracked_index = raw_match.get("tracked_player_index")
    if (
        not isinstance(tracked_index, int)
        or isinstance(tracked_index, bool)
        or not 0 <= tracked_index < len(players)
        or not _participant_matches_scoreboard_row(
            tracked_participants[0],
            players[tracked_index],
        )
    ):
        candidates = [
            index
            for index, player in enumerate(players)
            if _participant_matches_scoreboard_row(tracked_participants[0], player)
        ]
        if len(candidates) != 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The tracked player row cannot be matched to the saved scoreboard.",
            )
        tracked_index = candidates[0]

    return raw_match, players, participants, tracked_index


def _translate_provider_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ProviderAuthorizationError):
        detail = "Data source access was denied. Check the server-side provider credentials."
        if "VAL-MATCH-V1" in str(exc) or "Riot" in str(exc):
            detail = (
                "Riot API access was denied. Check that RIOT_API_KEY is valid; player match history additionally "
                "requires Riot-approved Production API access and RSO player opt-in."
            )
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
        )
    if isinstance(exc, ProviderBlockedError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The data source blocked or rate-limited the request. Try again later.",
        )
    if isinstance(exc, ProviderNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account was not found at the data source.")
    if isinstance(exc, ProviderUnavailableError):
        return HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The data source returned an unexpected or unavailable response.",
        )
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Data provider error.")


@router.get("/rating-config")
def rating_config() -> dict:
    return public_rating_config(VALORANT_RATING_CONFIG)


@router.post(
    "/accounts/{account_id}/sync",
    response_model=ValorantSyncResponse,
    status_code=status.HTTP_200_OK,
)
@limiter.limit("5/minute")
async def sync_account(
    payload: ValorantSyncRequest,
    request: Request,
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
    provider: GameProvider = Depends(get_valorant_provider),
) -> ValorantSyncResponse:
    try:
        return await sync_valorant_account(
            db,
            account,
            provider,
            queue=payload.queue,
            limit=payload.limit,
        )
    except (
        ProviderAuthorizationError,
        ProviderBlockedError,
        ProviderNotFoundError,
        ProviderUnavailableError,
    ) as exc:
        raise _translate_provider_error(exc) from exc


@router.post(
    "/accounts/{account_id}/scoreboard/extract",
    response_model=ScoreboardExtractionResponse,
)
@limiter.limit("5/minute")
async def extract_scoreboard_from_screenshot(
    request: Request,
    screenshot: UploadFile = File(...),
    source_format: Literal["ingame", "tracker_gg"] = Form(...),
    account: GameAccount = Depends(_valorant_account),
) -> ScoreboardExtractionResponse:
    image_bytes = await screenshot.read(5 * 1024 * 1024 + 1)
    try:
        return await run_in_threadpool(
            _extract_uploaded_scoreboard,
            image_bytes,
            source_format,
            f"{account.game_name}#{account.tag_line}",
        )
    except InvalidScoreboardImage as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except PaddleOCRUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    finally:
        await screenshot.close()


def _extract_uploaded_scoreboard(
    image_bytes: bytes,
    source_format: Literal["ingame", "tracker_gg"],
    account_name: str,
) -> ScoreboardExtractionResponse:
    image = prepare_screenshot(image_bytes)
    return extract_scoreboard(
        image,
        source_format,
        get_paddle_ocr_reader(),
        account_name,
    )


@router.post(
    "/accounts/{account_id}/scoreboard/validate",
    response_model=ScoreboardValidationResponse,
)
def validate_scoreboard(
    payload: ScoreboardConfirmation,
    account: GameAccount = Depends(_valorant_account),
) -> ScoreboardValidationResponse:
    del account
    return ScoreboardValidationResponse(validation_errors=scoreboard_validation_errors(payload))


@router.post(
    "/accounts/{account_id}/scoreboard/confirm",
    response_model=ScoreboardConfirmationResponse,
    status_code=status.HTTP_201_CREATED,
)
def confirm_scoreboard(
    payload: ScoreboardConfirmation,
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> ScoreboardConfirmationResponse:
    errors = scoreboard_validation_errors(payload)
    if errors:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=errors)

    tracked_index = payload.tracked_player_index
    team_a_rounds = payload.team_a_rounds
    team_b_rounds = payload.team_b_rounds
    if (
        tracked_index is None
        or tracked_index >= len(payload.players)
        or team_a_rounds is None
        or team_b_rounds is None
        or payload.played_at is None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Scoreboard confirmation is missing required validated fields.",
        )
    tracked = payload.players[tracked_index]
    played_at = payload.played_at
    match = Match(
        game="valorant",
        provider_id=f"screenshot:{account.id}:{uuid4()}",
        queue=payload.queue.strip().lower(),
        map_name=payload.map_name.strip(),
        played_at=played_at,
        source="screenshot",
        raw_json={
            "source_format": payload.source_format,
            "team_a_rounds": team_a_rounds,
            "team_b_rounds": team_b_rounds,
            "tracked_player_index": tracked_index,
            "players": [player.model_dump(mode="json") for player in payload.players],
        },
    )
    try:
        db.add(match)
        db.flush()
        for index, player in enumerate(payload.players):
            participant = MatchParticipant(
                match_id=match.id,
                game_account_id=account.id if index == tracked_index else None,
                player_ref=player.player_name.strip(),
                character=player.agent or "Unknown",
                team=player.team,
                result=_result_for_team(player.team, team_a_rounds, team_b_rounds),
                is_tracked=index == tracked_index,
                stats_json=_scoreboard_participant_stats(
                    player,
                    source_format=payload.source_format,
                    scoreboard_index=index,
                    team_a_rounds=team_a_rounds,
                    team_b_rounds=team_b_rounds,
                ),
            )
            db.add(participant)
        db.commit()
        db.refresh(match)
    except SQLAlchemyError:
        db.rollback()
        raise

    return ScoreboardConfirmationResponse(
        match_id=match.id,
        source="screenshot",
        player_name=tracked.player_name,
        saved_at=match.played_at,
    )


@router.get(
    "/accounts/{account_id}/scoreboard/{match_id}",
    response_model=SavedScoreboardEditResponse,
)
def get_saved_scoreboard_for_edit(
    match_id: str,
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> SavedScoreboardEditResponse:
    match = _owned_screenshot_match(match_id, account, db)
    raw_match, players, _, tracked_index = _saved_scoreboard_edit_state(match, account, db)
    try:
        return SavedScoreboardEditResponse(
            match_id=match.id,
            source_format=raw_match.get("source_format"),
            map_name=match.map_name or "",
            queue=match.queue,
            played_at=match.played_at,
            team_a_rounds=raw_match.get("team_a_rounds"),
            team_b_rounds=raw_match.get("team_b_rounds"),
            tracked_player_index=tracked_index,
            players=players,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The saved scoreboard does not contain editable match data.",
        ) from exc


@router.put(
    "/accounts/{account_id}/scoreboard/{match_id}",
    response_model=ScoreboardConfirmationResponse,
)
def update_saved_scoreboard(
    match_id: str,
    payload: ScoreboardConfirmation,
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> ScoreboardConfirmationResponse:
    match = _owned_screenshot_match(match_id, account, db)
    errors = scoreboard_validation_errors(payload)
    if errors:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=errors)
    tracked_index = payload.tracked_player_index
    team_a_rounds = payload.team_a_rounds
    team_b_rounds = payload.team_b_rounds
    if (
        tracked_index is None
        or team_a_rounds is None
        or team_b_rounds is None
        or payload.played_at is None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Scoreboard update is missing required validated fields.",
        )

    raw_match, old_players, participants, old_tracked_index = _saved_scoreboard_edit_state(
        match,
        account,
        db,
    )
    ordered_participants = _ordered_screenshot_participants(
        old_players,
        participants,
        tracked_index=old_tracked_index,
        account_id=account.id,
    )
    match.queue = payload.queue.strip().lower()
    match.map_name = payload.map_name.strip()
    match.played_at = payload.played_at
    match.raw_json = {
        **raw_match,
        "source_format": payload.source_format,
        "team_a_rounds": team_a_rounds,
        "team_b_rounds": team_b_rounds,
        "tracked_player_index": tracked_index,
        "players": [player.model_dump(mode="json") for player in payload.players],
    }

    try:
        for index, player in enumerate(payload.players):
            participant = ordered_participants[index]
            participant.game_account_id = account.id if index == tracked_index else None
            participant.player_ref = player.player_name.strip()
            participant.character = player.agent or "Unknown"
            participant.team = player.team
            participant.result = _result_for_team(player.team, team_a_rounds, team_b_rounds)
            participant.is_tracked = index == tracked_index
            participant.stats_json = _scoreboard_participant_stats(
                player,
                source_format=payload.source_format,
                scoreboard_index=index,
                team_a_rounds=team_a_rounds,
                team_b_rounds=team_b_rounds,
            )
        db.commit()
        db.refresh(match)
    except SQLAlchemyError:
        db.rollback()
        raise

    tracked = payload.players[tracked_index]
    return ScoreboardConfirmationResponse(
        match_id=match.id,
        source="screenshot",
        player_name=tracked.player_name,
        saved_at=match.played_at,
    )


@router.get(
    "/accounts/{account_id}/scoreboards",
    response_model=list[SavedScoreboardMatch],
)
def saved_scoreboards(
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> list[SavedScoreboardMatch]:
    rows = db.execute(
        select(Match, MatchParticipant)
        .join(MatchParticipant, MatchParticipant.match_id == Match.id)
        .where(
            Match.game == "valorant",
            Match.source == "screenshot",
            MatchParticipant.game_account_id == account.id,
            MatchParticipant.is_tracked.is_(True),
        )
        .order_by(Match.played_at.desc(), Match.id.desc())
    ).all()
    scoreboards: list[SavedScoreboardMatch] = []
    for match, participant in rows:
        stats = participant.stats_json
        if not isinstance(stats, dict):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A saved scoreboard is missing its player statistics.",
            )
        source_format = stats.get("source_format")
        if source_format not in {"ingame", "tracker_gg"}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A saved scoreboard has an unsupported source format.",
            )
        scoreboards.append(
            SavedScoreboardMatch(
                match_id=match.id,
                played_at=match.played_at,
                queue=match.queue,
                map_name=match.map_name or "Unknown",
                agent=participant.character,
                result=participant.result,
                source_format=source_format,
                kills=stats.get("kills"),
                deaths=stats.get("deaths"),
                assists=stats.get("assists"),
            )
        )
    return scoreboards


@router.post(
    "/accounts/{account_id}/scoreboard/{match_id}/analysis",
    response_model=ScoreboardAnalysisResponse,
)
@limiter.limit("3/minute")
async def analyze_scoreboard_match(
    request: Request,
    match_id: str,
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> ScoreboardAnalysisResponse:
    match = db.scalar(
        select(Match)
        .join(MatchParticipant, MatchParticipant.match_id == Match.id)
        .where(
            Match.id == match_id,
            Match.game == "valorant",
            Match.source == "screenshot",
            MatchParticipant.game_account_id == account.id,
            MatchParticipant.is_tracked.is_(True),
        )
    )
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match was not found.")

    participants = list(
        db.scalars(
            select(MatchParticipant).where(MatchParticipant.match_id == match.id)
        ).all()
    )
    try:
        context = build_scoreboard_analysis_context(
            match,
            participants,
            account_id=account.id,
        )
    except InvalidScoreboardAnalysisContext as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    try:
        analysis = await generate_scoreboard_analysis(context)
    except ScoreboardAnalysisNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Scoreboard analysis is unavailable. Configure the server-side OPENROUTER_API_KEY.",
        ) from exc
    except ScoreboardAnalysisRateLimited as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OpenRouter is rate-limiting analysis requests. Try again later.",
        ) from exc
    except ScoreboardAnalysisResponseTruncated as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "OpenRouter reached the output token limit before completing the analysis. "
                "Try again or increase the output limit."
            ),
        ) from exc
    except ScoreboardAnalysisProviderError as exc:
        if exc.status_code in {400, 404, 422}:
            detail = (
                f"OpenRouter rejected the configured model or request (HTTP {exc.status_code}). "
                "Check OPENROUTER_MODEL against the current model catalog."
            )
        elif exc.status_code in {401, 403}:
            detail = (
                f"OpenRouter rejected the API credentials or model access (HTTP {exc.status_code}). "
                "Check the server-side OpenRouter configuration."
            )
        elif exc.status_code == 402:
            detail = (
                "OpenRouter reported insufficient credits or model access (HTTP 402). "
                "Verify that the selected free model is available to this account."
            )
        elif exc.status_code is not None:
            detail = f"OpenRouter returned HTTP {exc.status_code}. Try again later."
        else:
            detail = "Could not reach OpenRouter. Check the API server's network connection and try again."
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detail,
        ) from exc

    return ScoreboardAnalysisResponse(match_id=match.id, **analysis.model_dump())


@router.get(
    "/accounts/{account_id}/matches/{match_id}/details",
    response_model=ValorantMatchDetails,
)
def account_match_details(
    match_id: str,
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> ValorantMatchDetails:
    match = db.scalar(
        select(Match)
        .join(MatchParticipant, MatchParticipant.match_id == Match.id)
        .where(
            Match.game == GAME_VALORANT,
            Match.source == "henrik",
            Match.provider_id == match_id,
            MatchParticipant.game_account_id == account.id,
            MatchParticipant.is_tracked.is_(True),
        )
    )
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Match was not found.",
        )
    return _henrik_match_details(match)


@router.get("/accounts/{account_id}/stats", response_model=ValorantStatsResponse)
def account_stats(
    queue: str | None = Query(default="competitive", max_length=40),
    agent: str | None = Query(default=None, max_length=80),
    map_name: str | None = Query(default=None, alias="map", max_length=100),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> ValorantStatsResponse:
    _validate_date_range(start_date, end_date)
    try:
        return get_valorant_stats(
            db,
            account,
            queue=_normalize_queue_filter(queue),
            agent=agent,
            map_name=map_name,
            start_date=start_date,
            end_date=end_date,
        )
    except NoMatchDataError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/accounts/{account_id}/rating", response_model=ValorantRatingResponse)
def account_rating(
    queue: str | None = Query(default="competitive", max_length=40),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> ValorantRatingResponse:
    _validate_date_range(start_date, end_date)
    try:
        return get_valorant_rating(
            db,
            account,
            queue=_normalize_queue_filter(queue),
            start_date=start_date,
            end_date=end_date,
        )
    except NoMatchDataError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/accounts/{account_id}/weaknesses", response_model=WeaknessResponse)
def account_weaknesses(
    queue: str | None = Query(default="competitive", max_length=40),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> WeaknessResponse:
    _validate_date_range(start_date, end_date)
    normalized_queue = _normalize_queue_filter(queue)
    scope = f"valorant:{(normalized_queue or 'all').lower()}"
    if start_date or end_date:
        start_scope = start_date.isoformat() if start_date else ""
        end_scope = end_date.isoformat() if end_date else ""
        scope = f"{scope}:{start_scope}:{end_scope}"
    categories = get_persisted_rating_categories(
        db,
        account_id=account.id,
        game="valorant",
        scope=scope,
    )
    try:
        if categories is None:
            rating = get_valorant_rating(
                db,
                account,
                queue=normalized_queue,
                start_date=start_date,
                end_date=end_date,
            )
            categories = rating.categories
    except NoMatchDataError:
        categories = None
    return build_weakness_response(
        account_id=account.id,
        game="valorant",
        scope=scope,
        categories=categories,
    )
