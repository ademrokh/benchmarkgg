from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Rating


class WeaknessMetric(BaseModel):
    key: str
    label: str
    value: float = Field(allow_inf_nan=False)
    unit: str
    percentile: float = Field(ge=0, le=100, allow_inf_nan=False)
    weight: float = Field(ge=0, allow_inf_nan=False)


class _RatingCategory(BaseModel):
    label: str
    score: float = Field(ge=0, le=100, allow_inf_nan=False)
    weight: float = Field(ge=0, allow_inf_nan=False)
    estimated: bool
    metrics: list[WeaknessMetric] = Field(min_length=1)


class WeaknessFocusArea(BaseModel):
    key: str
    label: str
    score: float
    weight: float
    estimated: bool
    metrics: list[WeaknessMetric]


class WeaknessResponse(BaseModel):
    account_id: str
    game: Literal["league", "valorant"]
    scope: str
    status: Literal["ready", "insufficient_data"]
    focus_areas: list[WeaknessFocusArea] = Field(default_factory=list)
    message: str | None = None


def get_persisted_rating_categories(
    db: Session,
    *,
    account_id: str,
    game: Literal["league", "valorant"],
    scope: str,
) -> object | None:
    rating = db.scalar(
        select(Rating)
        .where(
            Rating.game_account_id == account_id,
            Rating.game == game,
            Rating.scope == scope,
        )
        .order_by(Rating.created_at.desc())
    )
    if rating is None:
        return None
    explanation = rating.explanation_json
    if not isinstance(explanation, dict):
        return None
    if explanation.get("source") != "account_personal_history":
        return None
    if explanation.get("version") != "personal-v1":
        return None
    return rating.categories_json


def build_weakness_response(
    *,
    account_id: str,
    game: Literal["league", "valorant"],
    scope: str,
    categories: object,
) -> WeaknessResponse:
    if not isinstance(categories, dict) or len(categories) < 3:
        return _insufficient_data(account_id=account_id, game=game, scope=scope)

    if not all(isinstance(key, str) for key in categories):
        return _insufficient_data(account_id=account_id, game=game, scope=scope)

    try:
        parsed_categories = {
            key: _RatingCategory.model_validate(value)
            for key, value in categories.items()
        }
    except ValidationError:
        return _insufficient_data(account_id=account_id, game=game, scope=scope)

    weakest = sorted(
        parsed_categories.items(),
        key=lambda item: (item[1].score, item[0]),
    )[:3]
    focus_areas = [
        WeaknessFocusArea(
            key=key,
            label=category.label,
            score=category.score,
            weight=category.weight,
            estimated=category.estimated,
            metrics=category.metrics,
        )
        for key, category in weakest
    ]
    return WeaknessResponse(
        account_id=account_id,
        game=game,
        scope=scope,
        status="ready",
        focus_areas=focus_areas,
    )


def _insufficient_data(
    *,
    account_id: str,
    game: Literal["league", "valorant"],
    scope: str,
) -> WeaknessResponse:
    return WeaknessResponse(
        account_id=account_id,
        game=game,
        scope=scope,
        status="insufficient_data",
        message="Sync enough matches to generate three complete rating-based focus areas.",
    )
