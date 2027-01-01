from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    MemberAvailability,
    OrganizationEvent,
    OrganizationEventParticipant,
    OrganizationMembership,
    User,
)
from app.schemas import (
    AvailabilityKind,
    ConflictType,
    EventConflictSummary,
    EventStatus,
    EventType,
    Game,
    MemberAvailabilityCreate,
    MemberAvailabilityResponse,
    OrganizationEventCreate,
    OrganizationEventParticipantResponse,
    OrganizationEventResponse,
    OrganizationEventResponseUpdate,
    OrganizationEventUpdate,
    OrganizationRole,
    ParticipantDecision,
    ParticipantResponseStatus,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_query_datetime(value: datetime | None, field: str) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{field} must include a timezone offset.",
        )
    return value.astimezone(timezone.utc)


def _active_memberships(
    db: Session,
    organization_id: str,
    membership_ids: list[str],
) -> list[OrganizationMembership]:
    if not membership_ids:
        return []
    unique_ids = list(dict.fromkeys(membership_ids))
    memberships = list(
        db.scalars(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.id.in_(unique_ids),
            )
        ).all()
    )
    if len(memberships) != len(unique_ids) or any(m.status != "active" for m in memberships):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Participants must be active members of the organization.",
        )
    return memberships


def compute_conflicts(
    db: Session,
    organization_id: str,
    selected_membership_ids: list[str],
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_event_id: str | None = None,
) -> list[EventConflictSummary]:
    if not selected_membership_ids:
        return []
    unique_ids = list(dict.fromkeys(selected_membership_ids))
    conflicts: list[EventConflictSummary] = []

    event_rows = db.execute(
        select(
            OrganizationEvent,
            OrganizationEventParticipant,
            OrganizationMembership,
            User,
        )
        .join(
            OrganizationEventParticipant,
            OrganizationEventParticipant.event_id == OrganizationEvent.id,
        )
        .join(
            OrganizationMembership,
            OrganizationMembership.id == OrganizationEventParticipant.membership_id,
        )
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            OrganizationEvent.organization_id == organization_id,
            OrganizationEvent.status == EventStatus.SCHEDULED.value,
            OrganizationEvent.starts_at_utc < ends_at,
            OrganizationEvent.ends_at_utc > starts_at,
            OrganizationEventParticipant.membership_id.in_(unique_ids),
            OrganizationEventParticipant.response == ParticipantResponseStatus.ACCEPTED.value,
        )
    ).all()
    for event, _participant, _membership, user in event_rows:
        if exclude_event_id is not None and event.id == exclude_event_id:
            continue
        conflicts.append(
            EventConflictSummary(
                type=ConflictType.EVENT,
                membership_id=_membership.id,
                member_name=user.display_name or user.email,
                starts_at=event.starts_at_utc,
                ends_at=event.ends_at_utc,
                event_id=event.id,
                title=event.title,
                message=f"{user.display_name or user.email} has an accepted event: {event.title}",
            )
        )

    availability_rows = db.execute(
        select(MemberAvailability, OrganizationMembership, User)
        .join(OrganizationMembership, OrganizationMembership.id == MemberAvailability.membership_id)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            MemberAvailability.organization_id == organization_id,
            MemberAvailability.kind == AvailabilityKind.UNAVAILABLE.value,
            MemberAvailability.starts_at_utc < ends_at,
            MemberAvailability.ends_at_utc > starts_at,
            MemberAvailability.membership_id.in_(unique_ids),
        )
    ).all()
    for availability, _membership, user in availability_rows:
        conflicts.append(
            EventConflictSummary(
                type=ConflictType.UNAVAILABLE,
                membership_id=_membership.id,
                member_name=user.display_name or user.email,
                starts_at=availability.starts_at_utc,
                ends_at=availability.ends_at_utc,
                availability_id=availability.id,
                note=availability.note,
                message=f"{user.display_name or user.email} is unavailable",
            )
        )

    conflicts.sort(key=lambda item: (item.starts_at, item.ends_at, str(item.membership_id), item.type.value))
    return conflicts


def _conflict_detail(conflicts: list[EventConflictSummary]) -> dict[str, Any]:
    return {
        "message": "Scheduling conflict detected.",
        "conflicts": [conflict.model_dump(mode="json") for conflict in conflicts],
    }


def _participants_for_event(db: Session, event_id: str) -> list[OrganizationEventParticipantResponse]:
    rows = db.execute(
        select(OrganizationEventParticipant, OrganizationMembership, User)
        .join(
            OrganizationMembership,
            OrganizationMembership.id == OrganizationEventParticipant.membership_id,
        )
        .join(User, User.id == OrganizationMembership.user_id)
        .where(OrganizationEventParticipant.event_id == event_id)
        .order_by(OrganizationEventParticipant.id)
    ).all()
    return [
        OrganizationEventParticipantResponse(
            id=participant.id,
            membership_id=membership.id,
            user_id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=OrganizationRole(membership.role),
            response=ParticipantResponseStatus(participant.response),
            responded_at=participant.responded_at,
        )
        for participant, membership, user in rows
    ]


def event_response(
    db: Session,
    event: OrganizationEvent,
    conflicts: list[EventConflictSummary] | None = None,
) -> OrganizationEventResponse:
    return OrganizationEventResponse(
        id=event.id,
        organization_id=event.organization_id,
        title=event.title,
        description=event.description,
        event_type=EventType(event.event_type),
        game=Game(event.game) if event.game else None,
        starts_at_utc=event.starts_at_utc,
        ends_at_utc=event.ends_at_utc,
        timezone=event.timezone,
        status=EventStatus(event.status),
        created_by_membership_id=event.created_by_membership_id,
        created_at=event.created_at,
        updated_at=event.updated_at,
        participants=_participants_for_event(db, event.id),
        conflicts=conflicts or [],
    )


def get_scoped_event(db: Session, organization_id: str, event_id: str) -> OrganizationEvent:
    event = db.scalar(
        select(OrganizationEvent).where(
            OrganizationEvent.id == event_id,
            OrganizationEvent.organization_id == organization_id,
        )
    )
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")
    return event


def create_event(
    db: Session,
    membership: OrganizationMembership,
    payload: OrganizationEventCreate,
    *,
    confirm_conflicts: bool,
) -> OrganizationEventResponse:
    participant_ids = [str(item) for item in payload.participant_membership_ids]
    _active_memberships(db, membership.organization_id, participant_ids)
    conflicts = compute_conflicts(
        db,
        membership.organization_id,
        participant_ids,
        payload.starts_at,
        payload.ends_at,
    )
    if conflicts and not (confirm_conflicts or payload.confirm_conflicts):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_conflict_detail(conflicts))

    now = _now()
    event = OrganizationEvent(
        organization_id=membership.organization_id,
        title=payload.title,
        description=payload.description,
        event_type=payload.event_type.value,
        game=payload.game.value if payload.game else None,
        starts_at_utc=payload.starts_at,
        ends_at_utc=payload.ends_at,
        timezone=payload.timezone,
        status=EventStatus.SCHEDULED.value,
        created_by_membership_id=membership.id,
        created_at=now,
        updated_at=now,
    )
    db.add(event)
    try:
        db.flush()
        for participant_id in participant_ids:
            db.add(
                OrganizationEventParticipant(
                    event_id=event.id,
                    membership_id=participant_id,
                    response=ParticipantResponseStatus.INVITED.value,
                )
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Could not save the event.") from None
    db.refresh(event)
    return event_response(db, event, conflicts)


def list_events(
    db: Session,
    organization_id: str,
    *,
    start: datetime | None,
    end: datetime | None,
    page: int,
    page_size: int,
    game: Game | None,
    event_type: EventType | None,
    status_filter: EventStatus | None = None,
) -> tuple[list[OrganizationEventResponse], int]:
    now = _now()
    range_start = _parse_query_datetime(start, "start")
    range_end = _parse_query_datetime(end, "end")
    if range_start is None and range_end is None:
        range_start = now
        range_end = range_start + timedelta(days=30)
    elif range_start is None:
        assert range_end is not None
        range_start = range_end - timedelta(days=30)
    elif range_end is None:
        range_end = range_start + timedelta(days=30)
    assert range_start is not None and range_end is not None
    if range_end <= range_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end must be after start.",
        )
    if (range_end - range_start) > timedelta(days=366):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Date range cannot exceed 366 days.",
        )

    filters = [
        OrganizationEvent.organization_id == organization_id,
        OrganizationEvent.starts_at_utc < range_end,
        OrganizationEvent.ends_at_utc > range_start,
    ]
    if game is not None:
        filters.append(OrganizationEvent.game == game.value)
    if event_type is not None:
        filters.append(OrganizationEvent.event_type == event_type.value)
    if status_filter is not None:
        filters.append(OrganizationEvent.status == status_filter.value)
    total = int(
        db.scalar(select(func.count()).select_from(OrganizationEvent).where(*filters)) or 0
    )
    events = list(
        db.scalars(
            select(OrganizationEvent)
            .where(*filters)
            .order_by(OrganizationEvent.starts_at_utc, OrganizationEvent.created_at)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return [event_response(db, event) for event in events], total


def update_event(
    db: Session,
    organization_id: str,
    event: OrganizationEvent,
    payload: OrganizationEventUpdate,
    *,
    confirm_conflicts: bool,
) -> OrganizationEventResponse:
    if event.status == EventStatus.CANCELLED.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cancelled events cannot be edited.")

    starts_at = payload.starts_at if "starts_at" in payload.model_fields_set else event.starts_at_utc
    ends_at = payload.ends_at if "ends_at" in payload.model_fields_set else event.ends_at_utc
    if starts_at is None or ends_at is None or ends_at <= starts_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="ends_at must be after starts_at.",
        )

    if "participant_membership_ids" in payload.model_fields_set:
        assert payload.participant_membership_ids is not None
        participant_ids = [str(item) for item in payload.participant_membership_ids]
        _active_memberships(db, organization_id, participant_ids)
    else:
        participant_ids = list(
            db.scalars(
                select(OrganizationEventParticipant.membership_id).where(
                    OrganizationEventParticipant.event_id == event.id
                )
            ).all()
        )

    conflicts = compute_conflicts(
        db,
        organization_id,
        participant_ids,
        starts_at,
        ends_at,
        exclude_event_id=event.id,
    )
    if conflicts and not (confirm_conflicts or payload.confirm_conflicts):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_conflict_detail(conflicts))

    if "title" in payload.model_fields_set and payload.title is not None:
        event.title = payload.title
    if "description" in payload.model_fields_set:
        event.description = payload.description
    if "event_type" in payload.model_fields_set and payload.event_type is not None:
        event.event_type = payload.event_type.value
    if "game" in payload.model_fields_set:
        event.game = payload.game.value if payload.game is not None else None
    if "timezone" in payload.model_fields_set and payload.timezone is not None:
        event.timezone = payload.timezone
    event.starts_at_utc = starts_at
    event.ends_at_utc = ends_at
    event.updated_at = _now()
    if "participant_membership_ids" in payload.model_fields_set:
        existing = {
            participant.membership_id: participant
            for participant in db.scalars(
                select(OrganizationEventParticipant).where(
                    OrganizationEventParticipant.event_id == event.id
                )
            ).all()
        }
        requested = set(participant_ids)
        for membership_id, participant in existing.items():
            if membership_id not in requested:
                db.delete(participant)
        for membership_id in participant_ids:
            if membership_id not in existing:
                db.add(
                    OrganizationEventParticipant(
                        event_id=event.id,
                        membership_id=membership_id,
                        response=ParticipantResponseStatus.INVITED.value,
                    )
                )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Could not update the event.") from None
    db.refresh(event)
    return event_response(db, event, conflicts)


def delete_event(db: Session, event: OrganizationEvent) -> None:
    participants = list(
        db.scalars(
            select(OrganizationEventParticipant).where(
                OrganizationEventParticipant.event_id == event.id
            )
        ).all()
    )
    notified = any(
        participant.response != ParticipantResponseStatus.INVITED.value
        or participant.responded_at is not None
        for participant in participants
    )
    if notified:
        event.status = EventStatus.CANCELLED.value
        event.updated_at = _now()
        db.commit()
        return
    for participant in participants:
        db.delete(participant)
    db.delete(event)
    db.commit()


def respond_to_event(
    db: Session,
    event: OrganizationEvent,
    actor: OrganizationMembership,
    payload: OrganizationEventResponseUpdate,
) -> OrganizationEventResponse:
    if event.status == EventStatus.CANCELLED.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cancelled events cannot be answered.")
    participant = db.scalar(
        select(OrganizationEventParticipant).where(
            OrganizationEventParticipant.event_id == event.id,
            OrganizationEventParticipant.membership_id == actor.id,
        )
    )
    if participant is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only invited participants can respond to this event.",
        )
    participant.response = ParticipantDecision(payload.response).value
    participant.responded_at = _now()
    db.commit()
    db.refresh(event)
    return event_response(db, event)


def availability_response(availability: MemberAvailability) -> MemberAvailabilityResponse:
    return MemberAvailabilityResponse(
        id=availability.id,
        organization_id=availability.organization_id,
        membership_id=availability.membership_id,
        starts_at_utc=availability.starts_at_utc,
        ends_at_utc=availability.ends_at_utc,
        timezone=availability.timezone,
        kind=AvailabilityKind(availability.kind),
        note=availability.note,
        created_at=availability.created_at,
        updated_at=availability.updated_at,
    )


def create_availability(
    db: Session,
    actor: OrganizationMembership,
    payload: MemberAvailabilityCreate,
) -> MemberAvailabilityResponse:
    now = _now()
    availability = MemberAvailability(
        organization_id=actor.organization_id,
        membership_id=actor.id,
        starts_at_utc=payload.starts_at,
        ends_at_utc=payload.ends_at,
        timezone=payload.timezone,
        kind=payload.kind.value,
        note=payload.note,
        created_at=now,
        updated_at=now,
    )
    db.add(availability)
    db.commit()
    db.refresh(availability)
    return availability_response(availability)


def list_availability(
    db: Session,
    organization_id: str,
    *,
    start: datetime | None,
    end: datetime | None,
    membership_id: str | None,
) -> list[MemberAvailabilityResponse]:
    range_start = _parse_query_datetime(start, "start")
    range_end = _parse_query_datetime(end, "end")
    if range_start is not None and range_end is not None and range_end <= range_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end must be after start.",
        )
    if membership_id is not None:
        member = db.scalar(
            select(OrganizationMembership.id).where(
                OrganizationMembership.id == membership_id,
                OrganizationMembership.organization_id == organization_id,
            )
        )
        if member is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    query = select(MemberAvailability).where(MemberAvailability.organization_id == organization_id)
    if membership_id is not None:
        query = query.where(MemberAvailability.membership_id == membership_id)
    if range_end is not None:
        query = query.where(MemberAvailability.starts_at_utc < range_end)
    if range_start is not None:
        query = query.where(MemberAvailability.ends_at_utc > range_start)
    rows = db.scalars(
        query.order_by(MemberAvailability.starts_at_utc, MemberAvailability.created_at).limit(500)
    ).all()
    return [availability_response(row) for row in rows]


def get_scoped_availability(
    db: Session,
    organization_id: str,
    availability_id: str,
) -> MemberAvailability:
    availability = db.scalar(
        select(MemberAvailability).where(
            MemberAvailability.id == availability_id,
            MemberAvailability.organization_id == organization_id,
        )
    )
    if availability is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Availability entry not found.")
    return availability


def delete_availability(
    db: Session,
    actor: OrganizationMembership,
    availability: MemberAvailability,
    *,
    reason: str | None,
) -> None:
    if availability.membership_id != actor.id:
        if actor.role not in {OrganizationRole.OWNER.value, OrganizationRole.MANAGER.value}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the owner of the entry or a manager can remove it.",
            )
        if reason is None or not reason.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A documented reason is required when removing another member's availability.",
            )
    db.delete(availability)
    db.commit()


def delete_organization_event_data(db: Session, organization_id: str) -> None:
    event_ids = select(OrganizationEvent.id).where(OrganizationEvent.organization_id == organization_id)
    db.execute(
        delete(OrganizationEventParticipant).where(OrganizationEventParticipant.event_id.in_(event_ids))
    )
    db.execute(delete(OrganizationEvent).where(OrganizationEvent.organization_id == organization_id))
    db.execute(delete(MemberAvailability).where(MemberAvailability.organization_id == organization_id))
