from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.org_deps import get_org_membership, require_org_roles
from app.models import OrganizationMembership
from app.schemas import (
    Game,
    OrganizationRole,
    VODCommentCreate,
    VODCommentResponse,
    VODCommentUpdate,
    VODReviewCreate,
    VODReviewDetailResponse,
    VODReviewListResponse,
    VODReviewStatus,
    VODReviewUpdate,
)
from app.services import vod as vod_service

router = APIRouter(tags=["vod reviews"])

VOD_STAFF_ROLES = (
    OrganizationRole.OWNER,
    OrganizationRole.MANAGER,
    OrganizationRole.COACH,
)


@router.get(
    "/organizations/{organization_id}/vod-reviews",
    response_model=VODReviewListResponse,
)
def list_vod_reviews(
    organization_id: str,
    status_filter: VODReviewStatus | None = Query(default=None, alias="status"),
    game: Game | None = None,
    subject_membership_id: str | None = None,
    creator_membership_id: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> VODReviewListResponse:
    items, total = vod_service.list_reviews(
        db,
        organization_id,
        membership,
        status_filter=status_filter,
        game=game,
        subject_membership_id=subject_membership_id,
        creator_membership_id=creator_membership_id,
        created_from=created_from,
        created_to=created_to,
        page=page,
        page_size=page_size,
    )
    return VODReviewListResponse(items=items, total=total, page=page, page_size=page_size)


@router.post(
    "/organizations/{organization_id}/vod-reviews",
    response_model=VODReviewDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_vod_review(
    organization_id: str,
    payload: VODReviewCreate,
    membership: OrganizationMembership = Depends(require_org_roles(*VOD_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> VODReviewDetailResponse:
    return vod_service.create_review(db, membership, payload)


@router.get(
    "/organizations/{organization_id}/vod-reviews/{review_id}",
    response_model=VODReviewDetailResponse,
)
def get_vod_review(
    organization_id: str,
    review_id: str,
    membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> VODReviewDetailResponse:
    return vod_service.get_review_detail(db, organization_id, review_id, membership)


@router.patch(
    "/organizations/{organization_id}/vod-reviews/{review_id}",
    response_model=VODReviewDetailResponse,
)
def update_vod_review(
    organization_id: str,
    review_id: str,
    payload: VODReviewUpdate,
    membership: OrganizationMembership = Depends(require_org_roles(*VOD_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> VODReviewDetailResponse:
    review = vod_service.get_scoped_review(db, organization_id, review_id)
    return vod_service.update_review(db, review, membership, payload)


@router.delete(
    "/organizations/{organization_id}/vod-reviews/{review_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_vod_review(
    organization_id: str,
    review_id: str,
    membership: OrganizationMembership = Depends(require_org_roles(*VOD_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    review = vod_service.get_scoped_review(db, organization_id, review_id)
    vod_service.delete_review(db, review, membership)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/organizations/{organization_id}/vod-reviews/{review_id}/comments",
    response_model=VODCommentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_vod_comment(
    organization_id: str,
    review_id: str,
    payload: VODCommentCreate,
    membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> VODCommentResponse:
    review = vod_service.get_scoped_review(db, organization_id, review_id)
    return vod_service.add_comment(db, review, membership, payload)


@router.patch(
    "/organizations/{organization_id}/vod-reviews/{review_id}/comments/{comment_id}",
    response_model=VODCommentResponse,
)
def update_vod_comment(
    organization_id: str,
    review_id: str,
    comment_id: str,
    payload: VODCommentUpdate,
    membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> VODCommentResponse:
    review = vod_service.get_scoped_review(db, organization_id, review_id)
    comment = vod_service.get_scoped_comment_for_route(db, review, comment_id)
    return vod_service.update_comment(db, review, comment, membership, payload)


@router.delete(
    "/organizations/{organization_id}/vod-reviews/{review_id}/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_vod_comment(
    organization_id: str,
    review_id: str,
    comment_id: str,
    membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> Response:
    review = vod_service.get_scoped_review(db, organization_id, review_id)
    comment = vod_service.get_scoped_comment_for_route(db, review, comment_id)
    vod_service.delete_comment(db, review, comment, membership)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
