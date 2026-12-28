from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.games.league.config import LEAGUE_RATING_CONFIG
from app.games.league.riot_provider import RiotLeagueProvider
from app.games.league.schemas import (
    LeagueRatingResponse,
    LeagueStatsResponse,
    LeagueSyncResponse,
)
from app.games.league.service import (
    NoMatchDataError,
    get_league_rating,
    get_league_stats,
    sync_league_account,
)
from app.models import GameAccount
from app.providers.base import (
    GAME_LEAGUE,
    GameProvider,
    ProviderAuthorizationError,
    ProviderBlockedError,
    ProviderNotFoundError,
    ProviderUnavailableError,
)
from app.routers.accounts import get_owned_account
from app.schemas import LeagueSyncRequest
from app.services.rate_limit import limiter
from app.services.rating import public_rating_config
from app.services.weakness import (
    WeaknessResponse,
    build_weakness_response,
    get_persisted_rating_categories,
)

router = APIRouter(prefix="/league", tags=["league"])


async def get_league_provider() -> AsyncIterator[GameProvider]:
    provider = RiotLeagueProvider()
    try:
        yield provider
    finally:
        await provider.aclose()


def _league_account(account: GameAccount = Depends(get_owned_account)) -> GameAccount:
    if account.game != GAME_LEAGUE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This endpoint only supports linked League of Legends accounts.",
        )
    return account


def _normalize_queue_filter(queue: str | None) -> str | None:
    if not queue:
        return None
    normalized = queue.strip().lower()
    if not normalized or normalized == "all":
        return None
    return normalized


def _translate_provider_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ProviderAuthorizationError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Riot API access was denied. Check that RIOT_API_KEY is valid and enabled for League of Legends "
                "Account-V1, Summoner-V4, League-V4 and Match-V5."
            ),
        )
    if isinstance(exc, ProviderBlockedError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The Riot API rate limit was reached. Try again later.",
        )
    if isinstance(exc, ProviderNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Riot ID was not found. Check the spelling of the name and tag.",
        )
    if isinstance(exc, ProviderUnavailableError):
        return HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Riot Games API returned an unexpected or unavailable response.",
        )
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Data provider error.")


@router.get("/rating-config")
def rating_config() -> dict:
    return public_rating_config(LEAGUE_RATING_CONFIG)


@router.post(
    "/accounts/{account_id}/sync",
    response_model=LeagueSyncResponse,
    status_code=status.HTTP_200_OK,
)
@limiter.limit("5/minute")
async def sync_account(
    payload: LeagueSyncRequest,
    request: Request,
    account: GameAccount = Depends(_league_account),
    db: Session = Depends(get_db),
    provider: GameProvider = Depends(get_league_provider),
) -> LeagueSyncResponse:
    try:
        return await sync_league_account(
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


@router.get("/accounts/{account_id}/stats", response_model=LeagueStatsResponse)
def account_stats(
    queue: str | None = Query(default="ranked_solo", max_length=40),
    role: str | None = Query(default=None, max_length=20),
    champion: str | None = Query(default=None, max_length=80),
    account: GameAccount = Depends(_league_account),
    db: Session = Depends(get_db),
) -> LeagueStatsResponse:
    try:
        return get_league_stats(
            db,
            account,
            queue=_normalize_queue_filter(queue),
            role=role,
            champion=champion,
        )
    except NoMatchDataError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/accounts/{account_id}/rating", response_model=LeagueRatingResponse)
def account_rating(
    queue: str | None = Query(default="ranked_solo", max_length=40),
    account: GameAccount = Depends(_league_account),
    db: Session = Depends(get_db),
) -> LeagueRatingResponse:
    try:
        return get_league_rating(
            db,
            account,
            queue=_normalize_queue_filter(queue),
        )
    except NoMatchDataError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/accounts/{account_id}/weaknesses", response_model=WeaknessResponse)
def account_weaknesses(
    queue: str | None = Query(default="ranked_solo", max_length=40),
    account: GameAccount = Depends(_league_account),
    db: Session = Depends(get_db),
) -> WeaknessResponse:
    normalized_queue = _normalize_queue_filter(queue)
    scope = f"league:{(normalized_queue or 'all').lower()}"
    categories = get_persisted_rating_categories(
        db,
        account_id=account.id,
        game="league",
        scope=scope,
    )
    try:
        if categories is None:
            rating = get_league_rating(db, account, queue=normalized_queue)
            categories = rating.categories
    except NoMatchDataError:
        categories = None
    return build_weakness_response(
        account_id=account.id,
        game="league",
        scope=scope,
        categories=categories,
    )
