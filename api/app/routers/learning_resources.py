from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import YOUTUBE_API_KEY
from app.core.database import get_db
from app.models import GameAccount
from app.providers.base import (
    ProviderAuthorizationError,
    ProviderBlockedError,
    ProviderNotFoundError,
    ProviderUnavailableError,
)
from app.routers.accounts import get_owned_account
from app.services.learning_resources import (
    LearningResourcesResponse,
    YouTubeLearningResourcesProvider,
    get_learning_resources,
)
from app.services.rate_limit import limiter
from app.services.weakness import get_persisted_rating_categories

router = APIRouter(prefix="/learning-resources", tags=["learning resources"])


async def get_youtube_provider() -> AsyncIterator[YouTubeLearningResourcesProvider]:
    provider = YouTubeLearningResourcesProvider(YOUTUBE_API_KEY)
    try:
        yield provider
    finally:
        await provider.aclose()


@router.get(
    "/{game}/accounts/{account_id}",
    response_model=LearningResourcesResponse,
)
@limiter.limit("5/minute")
async def account_learning_resources(
    request: Request,
    game: Literal["league", "valorant"],
    scope: Annotated[str, Query(min_length=3, max_length=80)],
    account: Annotated[GameAccount, Depends(get_owned_account)],
    db: Annotated[Session, Depends(get_db)],
    provider: Annotated[YouTubeLearningResourcesProvider, Depends(get_youtube_provider)],
) -> LearningResourcesResponse:
    if account.game != game:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The selected game does not match the linked account.",
        )
    if not scope.startswith(f"{game}:"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="scope must belong to the selected game.",
        )

    categories = get_persisted_rating_categories(
        db,
        account_id=account.id,
        game=game,
        scope=scope,
    )
    try:
        return await get_learning_resources(
            db,
            provider,
            account_id=account.id,
            game=game,
            scope=scope,
            categories=categories,
        )
    except ProviderAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ProviderBlockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ProviderNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except ProviderUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
