from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import VALORANT_PROVIDER
from app.core.database import get_db
from app.games.valorant.config import VALORANT_RATING_CONFIG
from app.games.valorant.henrik_provider import HenrikValorantProvider
from app.games.valorant.provider import OpGgValorantProvider
from app.games.valorant.riot_provider import RiotValorantProvider
from app.games.valorant.schemas import (
    ValorantRatingResponse,
    ValorantStatsResponse,
    ValorantSyncResponse,
)
from app.games.valorant.service import (
    NoMatchDataError,
    get_valorant_rating,
    get_valorant_stats,
    sync_valorant_account,
)
from app.models import GameAccount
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

router = APIRouter(prefix="/valorant", tags=["valorant"])


async def get_valorant_provider() -> AsyncIterator[GameProvider]:
    if VALORANT_PROVIDER == "henrik":
        provider = HenrikValorantProvider()
    elif VALORANT_PROVIDER == "opgg":
        provider = OpGgValorantProvider()
    else:
        provider = RiotValorantProvider()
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
async def sync_account(
    payload: ValorantSyncRequest,
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
    provider: GameProvider = Depends(get_valorant_provider),
) -> ValorantSyncResponse:
    if provider.provider_name == "riot" and not account.verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Connect and verify this Riot account through Riot Sign On before syncing personal match data. "
                "Riot RSO is not configured for this application yet."
            ),
        )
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


@router.get("/accounts/{account_id}/stats", response_model=ValorantStatsResponse)
def account_stats(
    queue: str | None = Query(default="competitive", max_length=40),
    agent: str | None = Query(default=None, max_length=80),
    map_name: str | None = Query(default=None, alias="map", max_length=100),
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> ValorantStatsResponse:
    try:
        return get_valorant_stats(
            db,
            account,
            queue=_normalize_queue_filter(queue),
            agent=agent,
            map_name=map_name,
        )
    except NoMatchDataError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/accounts/{account_id}/rating", response_model=ValorantRatingResponse)
def account_rating(
    queue: str | None = Query(default="competitive", max_length=40),
    account: GameAccount = Depends(_valorant_account),
    db: Session = Depends(get_db),
) -> ValorantRatingResponse:
    try:
        return get_valorant_rating(
            db,
            account,
            queue=_normalize_queue_filter(queue),
        )
    except NoMatchDataError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
