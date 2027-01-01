from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import OrganizationMembership, User
from app.schemas import OrganizationRole


def get_org_membership(
    organization_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationMembership:
    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.status == "active",
        )
    )
    if membership is None:
        # Do not reveal whether the organization exists to nonmembers.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    return membership


def require_org_roles(*allowed_roles: OrganizationRole) -> Callable:
    if not allowed_roles:
        raise ValueError("At least one organization role must be specified.")
    allowed = {role.value for role in allowed_roles}

    def role_dependency(
        membership: OrganizationMembership = Depends(get_org_membership),
    ) -> OrganizationMembership:
        if membership.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this organization action.",
            )
        return membership

    return role_dependency
