from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.org_deps import get_org_membership, require_org_roles
from app.models import OrganizationMembership
from app.schemas import (
    EventStatus,
    EventType,
    Game,
    MemberAvailabilityCreate,
    MemberAvailabilityResponse,
    OrganizationEventCreate,
    OrganizationEventListResponse,
    OrganizationEventResponse,
    OrganizationEventResponseUpdate,
    OrganizationEventUpdate,
    OrganizationRole,
)
from app.services import events as event_service

router = APIRouter(tags=["organization events"])

EVENT_STAFF_ROLES = (
    OrganizationRole.OWNER,
    OrganizationRole.MANAGER,
    OrganizationRole.COACH,
)


@router.get(
    "/organizations/{organization_id}/events",
    response_model=OrganizationEventListResponse,
)
def list_events(
    organization_id: str,
    start: datetime | None = None,
    end: datetime | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    game: Game | None = None,
    event_type: EventType | None = None,
    status_filter: EventStatus | None = Query(default=None, alias="status"),
    _membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> OrganizationEventListResponse:
    items, total = event_service.list_events(
        db,
        organization_id,
        start=start,
        end=end,
        page=page,
        page_size=page_size,
        game=game,
        event_type=event_type,
        status_filter=status_filter,
    )
    return OrganizationEventListResponse(items=items, total=total, page=page, page_size=page_size)


@router.post(
    "/organizations/{organization_id}/events",
    response_model=OrganizationEventResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_event(
    organization_id: str,
    payload: OrganizationEventCreate,
    confirm_conflicts: bool = False,
    membership: OrganizationMembership = Depends(require_org_roles(*EVENT_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> OrganizationEventResponse:
    return event_service.create_event(
        db,
        membership,
        payload,
        confirm_conflicts=confirm_conflicts,
    )


@router.get(
    "/organizations/{organization_id}/events/{event_id}",
    response_model=OrganizationEventResponse,
)
def get_event(
    organization_id: str,
    event_id: str,
    _membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> OrganizationEventResponse:
    event = event_service.get_scoped_event(db, organization_id, event_id)
    return event_service.event_response(db, event)


@router.patch(
    "/organizations/{organization_id}/events/{event_id}",
    response_model=OrganizationEventResponse,
)
def update_event(
    organization_id: str,
    event_id: str,
    payload: OrganizationEventUpdate,
    confirm_conflicts: bool = False,
    _membership: OrganizationMembership = Depends(require_org_roles(*EVENT_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> OrganizationEventResponse:
    event = event_service.get_scoped_event(db, organization_id, event_id)
    return event_service.update_event(
        db,
        organization_id,
        event,
        payload,
        confirm_conflicts=confirm_conflicts,
    )


@router.delete(
    "/organizations/{organization_id}/events/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_event(
    organization_id: str,
    event_id: str,
    _membership: OrganizationMembership = Depends(require_org_roles(*EVENT_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    event = event_service.get_scoped_event(db, organization_id, event_id)
    event_service.delete_event(db, event)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/organizations/{organization_id}/events/{event_id}/response",
    response_model=OrganizationEventResponse,
)
def respond_to_event(
    organization_id: str,
    event_id: str,
    payload: OrganizationEventResponseUpdate,
    membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> OrganizationEventResponse:
    event = event_service.get_scoped_event(db, organization_id, event_id)
    return event_service.respond_to_event(db, event, membership, payload)


@router.get(
    "/organizations/{organization_id}/availability",
    response_model=list[MemberAvailabilityResponse],
)
def list_availability(
    organization_id: str,
    start: datetime | None = None,
    end: datetime | None = None,
    membership_id: str | None = None,
    _membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> list[MemberAvailabilityResponse]:
    return event_service.list_availability(
        db,
        organization_id,
        start=start,
        end=end,
        membership_id=membership_id,
    )


@router.post(
    "/organizations/{organization_id}/availability",
    response_model=MemberAvailabilityResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_availability(
    organization_id: str,
    payload: MemberAvailabilityCreate,
    membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> MemberAvailabilityResponse:
    return event_service.create_availability(db, membership, payload)


@router.delete(
    "/organizations/{organization_id}/availability/{availability_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_availability(
    organization_id: str,
    availability_id: str,
    reason: str | None = None,
    membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> Response:
    availability = event_service.get_scoped_availability(db, organization_id, availability_id)
    event_service.delete_availability(db, membership, availability, reason=reason)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
