from collections.abc import AsyncIterator
from datetime import date
from typing import Literal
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
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import get_db
from app.games.valorant.config import VALORANT_RATING_CONFIG
from app.games.valorant.henrik_provider import HenrikValorantProvider
from app.games.valorant.schemas import (
    ScoreboardConfirmation,
    ScoreboardConfirmationResponse,
    ScoreboardExtractionResponse,
    ScoreboardValidationResponse,
    ValorantRatingResponse,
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
    return VALORANT_RATING_CONFIG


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
            "players": [player.model_dump(mode="json") for player in payload.players],
        },
    )
    tracked_result = (
        "win"
        if team_a_rounds > team_b_rounds
        else "loss"
        if team_a_rounds < team_b_rounds
        else "draw"
    )
    try:
        db.add(match)
        db.flush()
        for index, player in enumerate(payload.players):
            result = (
                tracked_result
                if player.team == "team_a"
                else "loss"
                if tracked_result == "win"
                else "win"
                if tracked_result == "loss"
                else "draw"
            )
            stats = player.model_dump(mode="json", exclude_none=True)
            stats["rounds"] = team_a_rounds + team_b_rounds
            stats["won_rounds"] = (
                team_a_rounds if player.team == "team_a" else team_b_rounds
            )
            stats["source_format"] = payload.source_format
            stats["available_metrics"] = [
                metric
                for metric, value in (
                    ("kills", player.kills),
                    ("deaths", player.deaths),
                    ("assists", player.assists),
                    ("rounds", stats["rounds"]),
                    ("acs", player.acs),
                    ("adr", player.adr),
                    ("headshot_pct", player.headshot_pct),
                    ("kast_pct", player.kast_pct),
                    ("first_kills", player.first_kills),
                    ("first_deaths", player.first_deaths),
                )
                if value is not None
            ]
            participant = MatchParticipant(
                match_id=match.id,
                game_account_id=account.id if index == tracked_index else None,
                player_ref=player.player_name.strip(),
                character=player.agent or "Unknown",
                team=player.team,
                result=result,
                is_tracked=index == tracked_index,
                stats_json=stats,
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
