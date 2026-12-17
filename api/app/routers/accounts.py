from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import GameAccount, User
from app.schemas import Game, GameAccountCreate, GameAccountResponse

router = APIRouter(prefix="/accounts", tags=["linked accounts"])


@router.post("", response_model=GameAccountResponse, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: GameAccountCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GameAccount:
    game_name, tag_line = payload.parsed_riot_id()
    existing = db.scalar(
        select(GameAccount).where(
            GameAccount.user_id == user.id,
            GameAccount.game == payload.game.value,
            GameAccount.game_name == game_name,
            GameAccount.tag_line == tag_line,
            GameAccount.region == payload.region,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This Riot ID is already linked to your account for this game and region.",
        )

    account = GameAccount(
        user_id=user.id,
        game=payload.game.value,
        game_name=game_name,
        tag_line=tag_line,
        region=payload.region,
        platform=payload.platform,
        verified=False,
    )
    db.add(account)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This Riot ID is already linked to your account for this game and region.",
        ) from None
    db.refresh(account)
    return account


@router.get("", response_model=list[GameAccountResponse])
def list_accounts(
    game: Game | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GameAccount]:
    query = select(GameAccount).where(GameAccount.user_id == user.id)
    if game is not None:
        query = query.where(GameAccount.game == game.value)
    query = query.order_by(GameAccount.created_at.desc())
    return list(db.scalars(query).all())


def get_owned_account(
    account_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GameAccount:
    account = db.scalar(
        select(GameAccount).where(
            GameAccount.id == account_id,
            GameAccount.user_id == user.id,
        )
    )
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked account not found.")
    return account


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    account_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    account = db.scalar(
        select(GameAccount).where(
            GameAccount.id == account_id,
            GameAccount.user_id == user.id,
        )
    )
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked account not found.")
    db.delete(account)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
