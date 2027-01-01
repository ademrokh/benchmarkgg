from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.org_deps import get_org_membership, require_org_roles
from app.models import Organization, OrganizationMembership, User
from app.schemas import (
    OrganizationCreate,
    OrganizationGameAccountsReplace,
    OrganizationInvitationAcceptResponse,
    OrganizationInvitationCreate,
    OrganizationInvitationResponse,
    OrganizationMemberResponse,
    OrganizationMemberUpdate,
    OrganizationOwnershipTransferRequest,
    OrganizationResponse,
    OrganizationRole,
    OrganizationUpdate,
)
from app.services import organizations as org_service

router = APIRouter(tags=["organizations"])


@router.post("/organizations", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    return org_service.create_organization(db, user, payload)


@router.get("/organizations", response_model=list[OrganizationResponse])
def list_organizations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrganizationResponse]:
    return org_service.list_organizations(db, user)


@router.get("/organizations/{organization_id}", response_model=OrganizationResponse)
def get_organization(
    organization_id: str,
    membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    organization = db.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    return org_service.get_organization_response(organization, membership)


@router.patch("/organizations/{organization_id}", response_model=OrganizationResponse)
def update_organization(
    organization_id: str,
    payload: OrganizationUpdate,
    membership: OrganizationMembership = Depends(
        require_org_roles(OrganizationRole.OWNER, OrganizationRole.MANAGER)
    ),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    organization = db.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    updated = org_service.update_organization(db, organization, payload)
    return org_service.get_organization_response(updated, membership)


@router.delete("/organizations/{organization_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_organization(
    organization_id: str,
    confirm: bool = False,
    _membership: OrganizationMembership = Depends(require_org_roles(OrganizationRole.OWNER)),
    db: Session = Depends(get_db),
) -> Response:
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Deleting an organization requires explicit confirmation.",
        )
    organization = db.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    org_service.delete_organization(db, organization)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/organizations/{organization_id}/members", response_model=list[OrganizationMemberResponse])
def list_members(
    organization_id: str,
    _membership: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> list[OrganizationMemberResponse]:
    return org_service.list_members(db, organization_id)


@router.patch(
    "/organizations/{organization_id}/members/{membership_id}",
    response_model=OrganizationMemberResponse,
)
def update_member(
    organization_id: str,
    membership_id: str,
    payload: OrganizationMemberUpdate,
    actor: OrganizationMembership = Depends(
        require_org_roles(OrganizationRole.OWNER, OrganizationRole.MANAGER)
    ),
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    target = org_service.get_scoped_membership(db, organization_id, membership_id)
    return org_service.update_membership(db, actor, target, payload)


@router.delete("/organizations/{organization_id}/members/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_member(
    organization_id: str,
    membership_id: str,
    actor: OrganizationMembership = Depends(
        require_org_roles(OrganizationRole.OWNER, OrganizationRole.MANAGER)
    ),
    db: Session = Depends(get_db),
) -> Response:
    target = org_service.get_scoped_membership(db, organization_id, membership_id)
    org_service.remove_membership(db, actor, target)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/organizations/{organization_id}/members/{membership_id}/game-accounts",
    response_model=OrganizationMemberResponse,
)
def replace_member_game_accounts(
    organization_id: str,
    membership_id: str,
    payload: OrganizationGameAccountsReplace,
    actor: OrganizationMembership = Depends(get_org_membership),
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    target = org_service.get_scoped_membership(db, organization_id, membership_id)
    return org_service.replace_member_game_accounts(db, actor, target, payload)


@router.post(
    "/organizations/{organization_id}/invitations",
    response_model=OrganizationInvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_invitation(
    organization_id: str,
    payload: OrganizationInvitationCreate,
    actor: OrganizationMembership = Depends(
        require_org_roles(OrganizationRole.OWNER, OrganizationRole.MANAGER)
    ),
    db: Session = Depends(get_db),
) -> OrganizationInvitationResponse:
    return org_service.create_invitation(db, actor, payload)


@router.get(
    "/organizations/{organization_id}/invitations",
    response_model=list[OrganizationInvitationResponse],
)
def list_invitations(
    organization_id: str,
    _actor: OrganizationMembership = Depends(
        require_org_roles(OrganizationRole.OWNER, OrganizationRole.MANAGER)
    ),
    db: Session = Depends(get_db),
) -> list[OrganizationInvitationResponse]:
    return org_service.list_invitations(db, organization_id)


@router.delete(
    "/organizations/{organization_id}/invitations/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_invitation(
    organization_id: str,
    invitation_id: str,
    _actor: OrganizationMembership = Depends(
        require_org_roles(OrganizationRole.OWNER, OrganizationRole.MANAGER)
    ),
    db: Session = Depends(get_db),
) -> Response:
    invitation = org_service.get_scoped_invitation(db, organization_id, invitation_id)
    org_service.revoke_invitation(db, invitation)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/organizations/{organization_id}/invitations/{invitation_id}/resend",
    response_model=OrganizationInvitationResponse,
)
def resend_invitation(
    organization_id: str,
    invitation_id: str,
    actor: OrganizationMembership = Depends(
        require_org_roles(OrganizationRole.OWNER, OrganizationRole.MANAGER)
    ),
    db: Session = Depends(get_db),
) -> OrganizationInvitationResponse:
    invitation = org_service.get_scoped_invitation(db, organization_id, invitation_id)
    return org_service.resend_invitation(db, actor, invitation)


@router.post(
    "/organization-invitations/{token}/accept",
    response_model=OrganizationInvitationAcceptResponse,
)
def accept_invitation(
    token: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationInvitationAcceptResponse:
    return org_service.accept_invitation(db, user, token)


@router.post(
    "/organizations/{organization_id}/transfer-ownership",
    response_model=OrganizationMemberResponse,
)
def transfer_ownership(
    organization_id: str,
    payload: OrganizationOwnershipTransferRequest,
    actor: OrganizationMembership = Depends(require_org_roles(OrganizationRole.OWNER)),
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    return org_service.transfer_ownership(db, actor, payload)
