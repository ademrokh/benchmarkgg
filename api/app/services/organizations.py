from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
import secrets

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import FRONTEND_PUBLIC_URL
from app.models import (
    GameAccount,
    Organization,
    OrganizationInvitation,
    OrganizationMemberGameAccount,
    OrganizationMembership,
    User,
)
from app.schemas import (
    InvitableRole,
    MembershipStatus,
    OrganizationCreate,
    OrganizationGameAccountsReplace,
    OrganizationInvitationAcceptResponse,
    OrganizationInvitationCreate,
    OrganizationInvitationResponse,
    OrganizationInvitationStatus,
    OrganizationMemberResponse,
    OrganizationMemberUpdate,
    OrganizationOwnershipTransferRequest,
    OrganizationResponse,
    OrganizationRole,
    OrganizationUpdate,
)

INVITATION_TTL = timedelta(days=7)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:120] or "organization"


def _org_response(org: Organization, membership: OrganizationMembership) -> OrganizationResponse:
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        created_by_user_id=org.created_by_user_id,
        created_at=org.created_at,
        updated_at=org.updated_at,
        membership_id=membership.id,
        role=OrganizationRole(membership.role),
    )


def _invitation_status(invitation: OrganizationInvitation, now: datetime) -> OrganizationInvitationStatus:
    if invitation.accepted_at is not None:
        return OrganizationInvitationStatus.ACCEPTED
    if invitation.revoked_at is not None:
        return OrganizationInvitationStatus.REVOKED
    if invitation.expires_at <= now:
        return OrganizationInvitationStatus.EXPIRED
    return OrganizationInvitationStatus.PENDING


def _invitation_response(
    invitation: OrganizationInvitation,
    *,
    accept_url: str | None = None,
    now: datetime | None = None,
) -> OrganizationInvitationResponse:
    now = now or _now()
    return OrganizationInvitationResponse(
        id=invitation.id,
        organization_id=invitation.organization_id,
        email=invitation.email,
        role=InvitableRole(invitation.role),
        invited_by_membership_id=invitation.invited_by_membership_id,
        expires_at=invitation.expires_at,
        created_at=invitation.created_at,
        accepted_at=invitation.accepted_at,
        accepted_by_user_id=invitation.accepted_by_user_id,
        revoked_at=invitation.revoked_at,
        status=_invitation_status(invitation, now),
        accept_url=accept_url,
    )


def _accept_url(token: str) -> str:
    return f"{FRONTEND_PUBLIC_URL}/invitations/accept?token={token}"


def _member_response(db: Session, membership: OrganizationMembership) -> OrganizationMemberResponse:
    user = db.get(User, membership.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    account_rows = db.execute(
        select(GameAccount)
        .join(
            OrganizationMemberGameAccount,
            OrganizationMemberGameAccount.game_account_id == GameAccount.id,
        )
        .where(OrganizationMemberGameAccount.membership_id == membership.id)
        .order_by(GameAccount.game, GameAccount.game_name)
    ).scalars().all()
    return OrganizationMemberResponse(
        id=membership.id,
        organization_id=membership.organization_id,
        user_id=membership.user_id,
        email=user.email,
        display_name=user.display_name,
        role=OrganizationRole(membership.role),
        status=MembershipStatus(membership.status),
        joined_at=membership.joined_at,
        created_at=membership.created_at,
        game_accounts=[
            {
                "id": account.id,
                "game": account.game,
                "game_name": account.game_name,
                "tag_line": account.tag_line,
                "region": account.region,
                "platform": account.platform,
                "verified": account.verified,
            }
            for account in account_rows
        ],
    )


def create_organization(db: Session, user: User, payload: OrganizationCreate) -> OrganizationResponse:
    if payload.slug is not None:
        slug = payload.slug
        if db.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Organization slug is already in use.")
    else:
        base_slug = _slugify(payload.name)
        slug = base_slug
        suffix = 2
        while db.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
            slug = f"{base_slug[:130]}-{suffix}"
            suffix += 1

    now = _now()
    organization = Organization(
        name=payload.name,
        slug=slug,
        created_by_user_id=user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(organization)
    try:
        db.flush()
        membership = OrganizationMembership(
            organization_id=organization.id,
            user_id=user.id,
            role=OrganizationRole.OWNER.value,
            status=MembershipStatus.ACTIVE.value,
            joined_at=now,
            created_at=now,
        )
        db.add(membership)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Organization slug is already in use.") from None
    db.refresh(organization)
    db.refresh(membership)
    return _org_response(organization, membership)


def list_organizations(db: Session, user: User) -> list[OrganizationResponse]:
    rows = db.execute(
        select(Organization, OrganizationMembership)
        .join(OrganizationMembership, OrganizationMembership.organization_id == Organization.id)
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.status == MembershipStatus.ACTIVE.value,
        )
        .order_by(Organization.name)
    ).all()
    return [_org_response(org, membership) for org, membership in rows]


def get_organization_response(org: Organization, membership: OrganizationMembership) -> OrganizationResponse:
    return _org_response(org, membership)


def update_organization(
    db: Session,
    organization: Organization,
    payload: OrganizationUpdate,
) -> Organization:
    if (
        payload.slug is not None
        and payload.slug != organization.slug
        and db.scalar(
            select(Organization.id).where(
                Organization.slug == payload.slug,
                Organization.id != organization.id,
            )
        )
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Organization slug is already in use.")
    if payload.name is not None:
        organization.name = payload.name
    if payload.slug is not None:
        organization.slug = payload.slug
    organization.updated_at = _now()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Organization slug is already in use.") from None
    db.refresh(organization)
    return organization


def delete_organization(db: Session, organization: Organization) -> None:
    membership_ids = select(OrganizationMembership.id).where(
        OrganizationMembership.organization_id == organization.id
    )
    from app.services.events import delete_organization_event_data
    from app.services.vod import delete_organization_vod_data

    delete_organization_event_data(db, organization.id)
    delete_organization_vod_data(db, organization.id)
    db.execute(
        delete(OrganizationMemberGameAccount).where(
            OrganizationMemberGameAccount.membership_id.in_(membership_ids)
        )
    )
    db.execute(delete(OrganizationInvitation).where(OrganizationInvitation.organization_id == organization.id))
    db.execute(delete(OrganizationMembership).where(OrganizationMembership.organization_id == organization.id))
    db.delete(organization)
    db.commit()


def list_members(db: Session, organization_id: str) -> list[OrganizationMemberResponse]:
    memberships = db.scalars(
        select(OrganizationMembership)
        .where(OrganizationMembership.organization_id == organization_id)
        .order_by(OrganizationMembership.created_at)
    ).all()
    return [_member_response(db, membership) for membership in memberships]


def get_scoped_membership(db: Session, organization_id: str, membership_id: str) -> OrganizationMembership:
    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == organization_id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    return membership


def _active_owner_count(db: Session, organization_id: str) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(OrganizationMembership)
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.role == OrganizationRole.OWNER.value,
                OrganizationMembership.status == MembershipStatus.ACTIVE.value,
            )
        )
        or 0
    )


def _ensure_can_manage_target(actor: OrganizationMembership, target: OrganizationMembership) -> None:
    if actor.role == OrganizationRole.MANAGER.value and target.role == OrganizationRole.OWNER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Managers cannot modify an organization owner.",
        )


def update_membership(
    db: Session,
    actor: OrganizationMembership,
    target: OrganizationMembership,
    payload: OrganizationMemberUpdate,
) -> OrganizationMemberResponse:
    _ensure_can_manage_target(actor, target)
    if actor.role == OrganizationRole.MANAGER.value and payload.role == OrganizationRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Managers cannot promote a member to owner.",
        )
    new_role = payload.role.value if payload.role is not None else target.role
    new_status = payload.status.value if payload.status is not None else target.status
    was_active_owner = target.role == OrganizationRole.OWNER.value and target.status == MembershipStatus.ACTIVE.value
    will_be_active_owner = new_role == OrganizationRole.OWNER.value and new_status == MembershipStatus.ACTIVE.value
    if was_active_owner and not will_be_active_owner and _active_owner_count(db, target.organization_id) <= 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The last owner cannot be removed or demoted.",
        )
    was_removed = target.status == MembershipStatus.REMOVED.value
    if payload.role is not None:
        target.role = new_role
    if payload.status is not None:
        target.status = new_status
    if was_removed and new_status == MembershipStatus.ACTIVE.value:
        target.joined_at = _now()
    if new_status == MembershipStatus.REMOVED.value:
        db.execute(
            delete(OrganizationMemberGameAccount).where(
                OrganizationMemberGameAccount.membership_id == target.id
            )
        )
    db.commit()
    db.refresh(target)
    return _member_response(db, target)


def remove_membership(db: Session, actor: OrganizationMembership, target: OrganizationMembership) -> None:
    _ensure_can_manage_target(actor, target)
    if (
        target.status == MembershipStatus.ACTIVE.value
        and target.role == OrganizationRole.OWNER.value
        and _active_owner_count(db, target.organization_id) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The last owner cannot be removed.",
        )
    target.status = MembershipStatus.REMOVED.value
    db.execute(
        delete(OrganizationMemberGameAccount).where(
            OrganizationMemberGameAccount.membership_id == target.id
        )
    )
    db.commit()


def replace_member_game_accounts(
    db: Session,
    actor: OrganizationMembership,
    target: OrganizationMembership,
    payload: OrganizationGameAccountsReplace,
) -> OrganizationMemberResponse:
    if actor.role == OrganizationRole.COACH.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Coaches cannot assign roster game accounts.",
        )
    if actor.role == OrganizationRole.PLAYER.value and actor.id != target.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Players can only assign their own linked game accounts.",
        )
    if target.status != MembershipStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Game accounts can only be linked to active members.",
        )
    requested_ids = [str(item) for item in payload.game_account_ids]
    accounts: list[GameAccount] = []
    if requested_ids:
        accounts = list(db.scalars(select(GameAccount).where(GameAccount.id.in_(requested_ids))).all())
        found = {account.id for account in accounts}
        if len(found) != len(requested_ids):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game account not found.")
        if any(account.user_id != target.user_id for account in accounts):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Game accounts must belong to the member being linked.",
            )
    db.execute(
        delete(OrganizationMemberGameAccount).where(
            OrganizationMemberGameAccount.membership_id == target.id
        )
    )
    now = _now()
    for account in accounts:
        db.add(
            OrganizationMemberGameAccount(
                membership_id=target.id,
                game_account_id=account.id,
                created_at=now,
            )
        )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate game account link.") from None
    return _member_response(db, target)


def create_invitation(
    db: Session,
    actor: OrganizationMembership,
    payload: OrganizationInvitationCreate,
) -> OrganizationInvitationResponse:
    now = _now()
    email = str(payload.email).strip().lower()
    active_member_exists = db.scalar(
        select(OrganizationMembership.id)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            OrganizationMembership.organization_id == actor.organization_id,
            OrganizationMembership.status == MembershipStatus.ACTIVE.value,
            func.lower(User.email) == email,
        )
    )
    if active_member_exists is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This user is already an active member.")

    existing = db.scalar(
        select(OrganizationInvitation).where(
            OrganizationInvitation.organization_id == actor.organization_id,
            OrganizationInvitation.email == email,
            OrganizationInvitation.accepted_at.is_(None),
            OrganizationInvitation.revoked_at.is_(None),
        )
    )
    if existing is not None:
        if existing.expires_at > now:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active invitation already exists for this email.",
            )
        existing.revoked_at = now
        db.flush()

    token = secrets.token_urlsafe(32)
    invitation = OrganizationInvitation(
        organization_id=actor.organization_id,
        email=email,
        role=InvitableRole(payload.role).value,
        token_hash=_hash_token(token),
        invited_by_membership_id=actor.id,
        expires_at=now + INVITATION_TTL,
        created_at=now,
    )
    db.add(invitation)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active invitation already exists for this email.",
        ) from None
    db.refresh(invitation)
    return _invitation_response(invitation, accept_url=_accept_url(token), now=now)


def list_invitations(db: Session, organization_id: str) -> list[OrganizationInvitationResponse]:
    now = _now()
    invitations = db.scalars(
        select(OrganizationInvitation)
        .where(
            OrganizationInvitation.organization_id == organization_id,
            OrganizationInvitation.accepted_at.is_(None),
            OrganizationInvitation.revoked_at.is_(None),
        )
        .order_by(OrganizationInvitation.created_at.desc())
    ).all()
    return [_invitation_response(invitation, now=now) for invitation in invitations]


def get_scoped_invitation(db: Session, organization_id: str, invitation_id: str) -> OrganizationInvitation:
    invitation = db.scalar(
        select(OrganizationInvitation).where(
            OrganizationInvitation.id == invitation_id,
            OrganizationInvitation.organization_id == organization_id,
        )
    )
    if invitation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found.")
    return invitation


def revoke_invitation(db: Session, invitation: OrganizationInvitation) -> None:
    if invitation.accepted_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Accepted invitations cannot be revoked.")
    if invitation.revoked_at is None:
        invitation.revoked_at = _now()
        db.commit()


def resend_invitation(
    db: Session,
    actor: OrganizationMembership,
    invitation: OrganizationInvitation,
) -> OrganizationInvitationResponse:
    if invitation.accepted_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Accepted invitations cannot be resent.")
    if invitation.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Revoked invitations cannot be resent; create a new invitation.",
        )
    now = _now()
    invitation.revoked_at = now
    db.flush()
    token = secrets.token_urlsafe(32)
    replacement = OrganizationInvitation(
        organization_id=invitation.organization_id,
        email=invitation.email,
        role=invitation.role,
        token_hash=_hash_token(token),
        invited_by_membership_id=actor.id,
        expires_at=now + INVITATION_TTL,
        created_at=now,
    )
    db.add(replacement)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active invitation already exists for this email.",
        ) from None
    db.refresh(replacement)
    return _invitation_response(replacement, accept_url=_accept_url(token), now=now)


def _existing_membership(db: Session, organization_id: str, user_id: str) -> OrganizationMembership | None:
    return db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user_id,
        )
    )


def accept_invitation(db: Session, user: User, token: str) -> OrganizationInvitationAcceptResponse:
    now = _now()
    token_hash = _hash_token(token)
    invitation = db.scalar(
        select(OrganizationInvitation).where(OrganizationInvitation.token_hash == token_hash)
    )
    if invitation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found.")
    if invitation.email != user.email.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invitation email does not match the signed-in account.",
        )
    if invitation.accepted_at is not None:
        if invitation.accepted_by_user_id == user.id:
            membership = _existing_membership(db, invitation.organization_id, user.id)
            if membership is not None and membership.status == MembershipStatus.ACTIVE.value:
                return OrganizationInvitationAcceptResponse(
                    membership=_member_response(db, membership),
                    organization_id=invitation.organization_id,
                    already_accepted=True,
                )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invitation has already been accepted.")
    if invitation.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Invitation has been revoked.")
    if invitation.expires_at <= now:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Invitation has expired.")

    claimed = db.execute(
        update(OrganizationInvitation)
        .where(
            OrganizationInvitation.id == invitation.id,
            OrganizationInvitation.accepted_at.is_(None),
            OrganizationInvitation.revoked_at.is_(None),
            OrganizationInvitation.expires_at > now,
        )
        .values(accepted_at=now, accepted_by_user_id=user.id)
    )
    if claimed.rowcount != 1:
        db.rollback()
        current = db.scalar(
            select(OrganizationInvitation).where(OrganizationInvitation.id == invitation.id)
        )
        if (
            current is not None
            and current.accepted_at is not None
            and current.accepted_by_user_id == user.id
        ):
            membership = _existing_membership(db, current.organization_id, user.id)
            if membership is not None and membership.status == MembershipStatus.ACTIVE.value:
                return OrganizationInvitationAcceptResponse(
                    membership=_member_response(db, membership),
                    organization_id=current.organization_id,
                    already_accepted=True,
                )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invitation can no longer be accepted.",
        )

    membership = _existing_membership(db, invitation.organization_id, user.id)
    if membership is None:
        membership = OrganizationMembership(
            organization_id=invitation.organization_id,
            user_id=user.id,
            role=invitation.role,
            status=MembershipStatus.ACTIVE.value,
            joined_at=now,
            created_at=now,
        )
        db.add(membership)
    elif membership.status != MembershipStatus.ACTIVE.value:
        membership.role = invitation.role
        membership.status = MembershipStatus.ACTIVE.value
        membership.joined_at = now
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _existing_membership(db, invitation.organization_id, user.id)
        if existing is not None and existing.status == MembershipStatus.ACTIVE.value:
            return OrganizationInvitationAcceptResponse(
                membership=_member_response(db, existing),
                organization_id=invitation.organization_id,
                already_accepted=True,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invitation could not be accepted.",
        ) from None
    db.refresh(membership)
    return OrganizationInvitationAcceptResponse(
        membership=_member_response(db, membership),
        organization_id=invitation.organization_id,
        already_accepted=False,
    )


def transfer_ownership(
    db: Session,
    actor: OrganizationMembership,
    payload: OrganizationOwnershipTransferRequest,
) -> OrganizationMemberResponse:
    target = get_scoped_membership(db, actor.organization_id, str(payload.new_owner_membership_id))
    if target.id == actor.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose another member as the new owner.")
    if target.status != MembershipStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ownership can only be transferred to an active member.",
        )
    actor.role = OrganizationRole.MANAGER.value
    target.role = OrganizationRole.OWNER.value
    db.commit()
    db.refresh(target)
    return _member_response(db, target)
