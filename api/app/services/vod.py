from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    OrganizationMembership,
    User,
    VODComment,
    VODReview,
)
from app.schemas import (
    Game,
    VODCommentCreate,
    VODCommentResponse,
    VODCommentTag,
    VODCommentUpdate,
    VODReviewCreate,
    VODReviewDetailResponse,
    VODReviewResponse,
    VODReviewStatus,
    VODReviewUpdate,
)
from app.services.vod_urls import validate_vod_url

STAFF_ROLES = {"owner", "manager", "coach"}
ALLOWED_STATUS_TRANSITIONS = {
    VODReviewStatus.PENDING.value: {VODReviewStatus.IN_REVIEW.value},
    VODReviewStatus.IN_REVIEW.value: {VODReviewStatus.COMPLETED.value},
    VODReviewStatus.COMPLETED.value: {VODReviewStatus.IN_REVIEW.value},
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _display_name(db: Session, membership_id: str) -> str | None:
    row = db.execute(
        select(User.display_name, User.email)
        .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
        .where(OrganizationMembership.id == membership_id)
    ).first()
    if row is None:
        return None
    return row.display_name or row.email


def _review_response(db: Session, review: VODReview) -> VODReviewResponse:
    return VODReviewResponse(
        id=review.id,
        organization_id=review.organization_id,
        subject_membership_id=review.subject_membership_id,
        subject_display_name=_display_name(db, review.subject_membership_id),
        created_by_membership_id=review.created_by_membership_id,
        created_by_display_name=_display_name(db, review.created_by_membership_id),
        game=Game(review.game),
        video_url=review.video_url,
        title=review.title,
        duration_ms=review.duration_ms,
        status=VODReviewStatus(review.status),
        created_at=review.created_at,
        updated_at=review.updated_at,
    )


def _comment_response(db: Session, comment: VODComment) -> VODCommentResponse:
    return VODCommentResponse(
        id=comment.id,
        review_id=comment.review_id,
        created_by_membership_id=comment.created_by_membership_id,
        created_by_display_name=_display_name(db, comment.created_by_membership_id),
        timestamp_ms=comment.timestamp_ms,
        tag=VODCommentTag(comment.tag),
        body=comment.body,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
    )


def _review_detail(db: Session, review: VODReview) -> VODReviewDetailResponse:
    base = _review_response(db, review)
    comments = db.scalars(
        select(VODComment)
        .where(VODComment.review_id == review.id)
        .order_by(VODComment.timestamp_ms, VODComment.created_at)
    ).all()
    return VODReviewDetailResponse(
        **base.model_dump(),
        comments=[_comment_response(db, comment) for comment in comments],
    )


def _can_view_review(actor: OrganizationMembership, review: VODReview) -> bool:
    if actor.role in STAFF_ROLES:
        return True
    return actor.role == "player" and review.subject_membership_id == actor.id


def _require_view_access(actor: OrganizationMembership, review: VODReview) -> None:
    if not _can_view_review(actor, review):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this VOD review.",
        )


def _require_staff(actor: OrganizationMembership) -> None:
    if actor.role not in STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only organization staff can manage VOD reviews.",
        )


def get_scoped_review(db: Session, organization_id: str, review_id: str) -> VODReview:
    review = db.scalar(
        select(VODReview).where(
            VODReview.id == review_id,
            VODReview.organization_id == organization_id,
        )
    )
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="VOD review not found.")
    return review


def _parse_query_datetime(value: datetime | None, field: str) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{field} must include a timezone offset.",
        )
    return value.astimezone(timezone.utc)


def list_reviews(
    db: Session,
    organization_id: str,
    actor: OrganizationMembership,
    *,
    status_filter: VODReviewStatus | None,
    game: Game | None,
    subject_membership_id: str | None,
    creator_membership_id: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    page: int,
    page_size: int,
) -> tuple[list[VODReviewResponse], int]:
    filters: list[Any] = [VODReview.organization_id == organization_id]
    if actor.role not in STAFF_ROLES:
        filters.append(VODReview.subject_membership_id == actor.id)
    if status_filter is not None:
        filters.append(VODReview.status == status_filter.value)
    if game is not None:
        filters.append(VODReview.game == game.value)
    if subject_membership_id is not None:
        filters.append(VODReview.subject_membership_id == subject_membership_id)
    if creator_membership_id is not None:
        filters.append(VODReview.created_by_membership_id == creator_membership_id)
    parsed_from = _parse_query_datetime(created_from, "created_from")
    parsed_to = _parse_query_datetime(created_to, "created_to")
    if parsed_from is not None and parsed_to is not None and parsed_to < parsed_from:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="created_to must not be earlier than created_from.",
        )
    if parsed_from is not None:
        filters.append(VODReview.created_at >= parsed_from)
    if parsed_to is not None:
        filters.append(VODReview.created_at <= parsed_to)
    total = int(db.scalar(select(func.count()).select_from(VODReview).where(*filters)) or 0)
    reviews = db.scalars(
        select(VODReview)
        .where(*filters)
        .order_by(VODReview.created_at.desc(), VODReview.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [_review_response(db, review) for review in reviews], total


def get_review_detail(
    db: Session,
    organization_id: str,
    review_id: str,
    actor: OrganizationMembership,
) -> VODReviewDetailResponse:
    review = get_scoped_review(db, organization_id, review_id)
    _require_view_access(actor, review)
    return _review_detail(db, review)


def create_review(
    db: Session,
    actor: OrganizationMembership,
    payload: VODReviewCreate,
) -> VODReviewDetailResponse:
    _require_staff(actor)
    subject = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.id == str(payload.subject_membership_id),
            OrganizationMembership.organization_id == actor.organization_id,
        )
    )
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    if subject.status != "active" or subject.role != "player":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="VOD reviews require an active organization player.",
        )
    normalized_url = validate_vod_url(payload.video_url)
    now = _now()
    review = VODReview(
        organization_id=actor.organization_id,
        subject_membership_id=subject.id,
        created_by_membership_id=actor.id,
        game=payload.game.value,
        video_url=normalized_url,
        title=payload.title,
        duration_ms=payload.duration_ms,
        status=VODReviewStatus.PENDING.value,
        created_at=now,
        updated_at=now,
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return _review_detail(db, review)


def update_review(
    db: Session,
    review: VODReview,
    actor: OrganizationMembership,
    payload: VODReviewUpdate,
) -> VODReviewDetailResponse:
    _require_staff(actor)
    if "status" in payload.model_fields_set and payload.status is not None:
        new_status = payload.status.value
        if new_status == review.status:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The review is already in that status.",
            )
        allowed = ALLOWED_STATUS_TRANSITIONS.get(review.status, set())
        if new_status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot change review status from {review.status} to {new_status}.",
            )
        review.status = new_status
    if "video_url" in payload.model_fields_set:
        assert payload.video_url is not None
        review.video_url = validate_vod_url(payload.video_url)
    if "title" in payload.model_fields_set:
        review.title = payload.title
    if "duration_ms" in payload.model_fields_set:
        if payload.duration_ms is not None:
            max_timestamp = db.scalar(
                select(func.max(VODComment.timestamp_ms)).where(VODComment.review_id == review.id)
            )
            if max_timestamp is not None and max_timestamp > payload.duration_ms:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Duration cannot be shorter than existing comment timestamps.",
                )
        review.duration_ms = payload.duration_ms
    review.updated_at = _now()
    db.commit()
    db.refresh(review)
    return _review_detail(db, review)


def delete_review(db: Session, review: VODReview, actor: OrganizationMembership) -> None:
    _require_staff(actor)
    db.execute(delete(VODComment).where(VODComment.review_id == review.id))
    db.delete(review)
    db.commit()


def _get_scoped_comment(db: Session, review: VODReview, comment_id: str) -> VODComment:
    comment = db.scalar(
        select(VODComment).where(
            VODComment.id == comment_id,
            VODComment.review_id == review.id,
        )
    )
    if comment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found.")
    return comment


def _validate_comment_timestamp(review: VODReview, timestamp_ms: int) -> None:
    if timestamp_ms < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="timestamp_ms must be zero or greater.",
        )
    if review.duration_ms is not None and timestamp_ms > review.duration_ms:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="timestamp_ms must not exceed the video duration.",
        )


def add_comment(
    db: Session,
    review: VODReview,
    actor: OrganizationMembership,
    payload: VODCommentCreate,
) -> VODCommentResponse:
    _require_view_access(actor, review)
    _validate_comment_timestamp(review, payload.timestamp_ms)
    now = _now()
    comment = VODComment(
        review_id=review.id,
        created_by_membership_id=actor.id,
        timestamp_ms=payload.timestamp_ms,
        tag=payload.tag.value,
        body=payload.body,
        created_at=now,
        updated_at=now,
    )
    db.add(comment)
    review.updated_at = now
    db.commit()
    db.refresh(comment)
    return _comment_response(db, comment)


def update_comment(
    db: Session,
    review: VODReview,
    comment: VODComment,
    actor: OrganizationMembership,
    payload: VODCommentUpdate,
) -> VODCommentResponse:
    _require_view_access(actor, review)
    if actor.role not in STAFF_ROLES and comment.created_by_membership_id != actor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Players can only edit their own replies, not coach feedback.",
        )
    if payload.timestamp_ms is not None:
        _validate_comment_timestamp(review, payload.timestamp_ms)
        comment.timestamp_ms = payload.timestamp_ms
    if payload.tag is not None:
        comment.tag = payload.tag.value
    if payload.body is not None:
        comment.body = payload.body
    comment.updated_at = _now()
    db.commit()
    db.refresh(comment)
    return _comment_response(db, comment)


def delete_comment(
    db: Session,
    review: VODReview,
    comment: VODComment,
    actor: OrganizationMembership,
) -> None:
    _require_view_access(actor, review)
    if actor.role not in STAFF_ROLES and comment.created_by_membership_id != actor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Players cannot delete coach feedback.",
        )
    db.delete(comment)
    db.commit()


def get_scoped_comment_for_route(db: Session, review: VODReview, comment_id: str) -> VODComment:
    return _get_scoped_comment(db, review, comment_id)


def delete_organization_vod_data(db: Session, organization_id: str) -> None:
    review_ids = select(VODReview.id).where(VODReview.organization_id == organization_id)
    db.execute(delete(VODComment).where(VODComment.review_id.in_(review_ids)))
    db.execute(delete(VODReview).where(VODReview.organization_id == organization_id))
