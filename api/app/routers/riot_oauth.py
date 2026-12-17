import secrets
from collections.abc import AsyncIterator
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import COOKIE_SAMESITE, COOKIE_SECURE, FRONTEND_URL
from app.core.database import get_db
from app.core.deps import get_current_user
from app.games.league.riot_provider import normalize_platform_region
from app.models import GameAccount, User
from app.providers.base import (
    GAME_LEAGUE,
    ProviderAuthorizationError,
    ProviderBlockedError,
    ProviderNotFoundError,
    ProviderUnavailableError,
)
from app.services.riot_rso import (
    RSO_STATE_COOKIE,
    RSO_STATE_COOKIE_PATH,
    RSO_STATE_TTL_MINUTES,
    RiotRsoClient,
    RsoNotConfiguredError,
    RsoStateError,
    create_rso_state,
    parse_rso_state,
)

router = APIRouter(prefix="/riot/oauth", tags=["riot sign on"])


async def get_rso_client() -> AsyncIterator[RiotRsoClient]:
    client = RiotRsoClient()
    try:
        yield client
    finally:
        await client.aclose()


def _error_message(exc: Exception) -> str:
    if isinstance(exc, RsoNotConfiguredError):
        return str(exc)
    if isinstance(exc, ProviderAuthorizationError):
        return "Riot rejected the application's Sign On credentials. Check the server RSO configuration."
    if isinstance(exc, ProviderBlockedError):
        return "Riot Sign On rate limit reached. Try again later."
    if isinstance(exc, ProviderNotFoundError):
        return "Riot account was not found for this Sign On session."
    if isinstance(exc, ProviderUnavailableError):
        return str(exc)
    return "Could not verify your Riot account. Try again."


def _dashboard_redirect(query: dict[str, str], *, clear_state_cookie: bool = False) -> RedirectResponse:
    response = RedirectResponse(
        url=f"{FRONTEND_URL}/dashboard?{urlencode(query)}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
    if clear_state_cookie:
        response.delete_cookie(RSO_STATE_COOKIE, path=RSO_STATE_COOKIE_PATH)
    return response


def _error_redirect(message: str) -> RedirectResponse:
    return _dashboard_redirect(
        {"game": "league", "league_error": message},
        clear_state_cookie=True,
    )


@router.get("/start")
def start_riot_oauth(
    response: Response,
    region: str = Query(default="euw", max_length=16),
    game: str = Query(default="league", max_length=20),
    account_id: str | None = Query(default=None, max_length=36),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    client: RiotRsoClient = Depends(get_rso_client),
) -> dict[str, str]:
    if game.strip().lower() != GAME_LEAGUE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Riot Sign On is currently enabled for League of Legends account linking only.",
        )
    if not client.configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Riot Sign On is not configured on this server. Set RIOT_RSO_CLIENT_ID, "
                "RIOT_RSO_CLIENT_SECRET and RIOT_RSO_REDIRECT_URI."
            ),
        )

    region_value = region
    if account_id:
        account = db.scalar(
            select(GameAccount).where(
                GameAccount.id == account_id,
                GameAccount.user_id == user.id,
            )
        )
        if account is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked account not found.")
        if account.game != GAME_LEAGUE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Riot Sign On verification is only available for League of Legends accounts.",
            )
        if account.verified:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This League of Legends account is already verified.",
            )
        region_value = account.region

    normalized_region = region_value.strip().lower()
    try:
        normalize_platform_region(normalized_region)
    except ProviderUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported League of Legends platform region.",
        ) from exc

    state = create_rso_state(
        user.id,
        normalized_region,
        game=GAME_LEAGUE,
        account_id=account_id,
    )
    response.set_cookie(
        key=RSO_STATE_COOKIE,
        value=state,
        max_age=RSO_STATE_TTL_MINUTES * 60,
        path=RSO_STATE_COOKIE_PATH,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,  # type: ignore[arg-type]
    )
    return {"authorize_url": client.build_authorize_url(state)}


@router.get("/callback")
async def riot_oauth_callback(
    request: Request,
    code: str | None = Query(default=None, max_length=2048),
    state: str | None = Query(default=None, max_length=4096),
    error: str | None = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    client: RiotRsoClient = Depends(get_rso_client),
) -> RedirectResponse:
    if error:
        return _error_redirect("Riot sign-in was cancelled or denied.")
    if not code or not state:
        return _error_redirect("Riot Sign On callback is missing the authorization code or state.")

    state_cookie = request.cookies.get(RSO_STATE_COOKIE)
    if not state_cookie or not secrets.compare_digest(state_cookie, state):
        return _error_redirect(
            "Riot Sign On verification did not match this browser session. Start verification again."
        )

    try:
        state_payload = parse_rso_state(state)
    except RsoStateError as exc:
        return _error_redirect(str(exc))

    user_id = str(state_payload["sub"])
    region = str(state_payload["region"]).strip().lower()
    requested_account_id = state_payload.get("account_id")
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        return _error_redirect("The Benchmark.gg account for this sign-in no longer exists.")

    selected_account: GameAccount | None = None
    if isinstance(requested_account_id, str) and requested_account_id:
        selected_account = db.scalar(
            select(GameAccount).where(
                GameAccount.id == requested_account_id,
                GameAccount.user_id == user.id,
            )
        )
        if selected_account is None:
            return _error_redirect("The linked League of Legends account for this verification no longer exists.")
        if selected_account.game != GAME_LEAGUE:
            return _error_redirect("Riot Sign On verification is only available for League of Legends accounts.")

    try:
        platform_region = normalize_platform_region(region)
        access_token = await client.exchange_code(code)
        identity = await client.fetch_account_me(access_token, platform_region)
    except (
        RsoNotConfiguredError,
        ProviderAuthorizationError,
        ProviderBlockedError,
        ProviderNotFoundError,
        ProviderUnavailableError,
    ) as exc:
        return _error_redirect(_error_message(exc))

    puuid = str(identity.get("puuid") or "").strip()
    game_name = str(identity.get("gameName") or "").strip()
    tag_line = str(identity.get("tagLine") or "").strip()
    if not puuid or not game_name or not tag_line:
        return _error_redirect("Riot Sign On did not return a complete Riot account identity.")
    if len(puuid) > 160 or len(game_name) > 80 or len(tag_line) > 20:
        return _error_redirect("Riot Sign On returned an unsupported Riot account identity.")

    existing_by_puuid = db.scalar(
        select(GameAccount).where(
            GameAccount.user_id == user.id,
            GameAccount.game == GAME_LEAGUE,
            GameAccount.provider_account_id == puuid,
        )
    )
    if (
        selected_account is not None
        and existing_by_puuid is not None
        and selected_account.id != existing_by_puuid.id
    ):
        return _error_redirect(
            "This Riot account is already linked to another League of Legends account on your profile."
        )
    if (
        selected_account is not None
        and selected_account.verified
        and selected_account.provider_account_id
        and selected_account.provider_account_id != puuid
    ):
        return _error_redirect(
            "This linked League of Legends account is already verified by a different Riot account."
        )

    account = existing_by_puuid or selected_account
    if account is None:
        account = db.scalar(
            select(GameAccount).where(
                GameAccount.user_id == user.id,
                GameAccount.game == GAME_LEAGUE,
                func.lower(GameAccount.game_name) == game_name.lower(),
                func.lower(GameAccount.tag_line) == tag_line.lower(),
                func.lower(GameAccount.region) == region,
            )
        )

    if account is None:
        account = GameAccount(
            user_id=user.id,
            game=GAME_LEAGUE,
            game_name=game_name,
            tag_line=tag_line,
            region=region,
            platform="pc",
            verified=True,
            provider_account_id=puuid,
        )
        db.add(account)
    else:
        # Keep the region of an already-linked account when RSO found it by PUUID so an
        # unrelated start region cannot move an existing verified account to another shard.
        if selected_account is None and existing_by_puuid is not None and account.verified:
            region = account.region
        conflict = db.scalar(
            select(GameAccount).where(
                GameAccount.user_id == user.id,
                GameAccount.game == GAME_LEAGUE,
                func.lower(GameAccount.game_name) == game_name.lower(),
                func.lower(GameAccount.tag_line) == tag_line.lower(),
                func.lower(GameAccount.region) == region,
                GameAccount.id != account.id,
            )
        )
        if conflict is not None:
            return _error_redirect("That Riot account is already linked to your Benchmark.gg account.")
        account.game_name = game_name
        account.tag_line = tag_line
        account.region = region
        account.platform = "pc"
        account.verified = True
        account.provider_account_id = puuid

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _error_redirect("That Riot account is already linked to your Benchmark.gg account.")
    db.refresh(account)

    return _dashboard_redirect(
        {"game": GAME_LEAGUE, "account_id": account.id, "league": "verified"},
        clear_state_cookie=True,
    )
