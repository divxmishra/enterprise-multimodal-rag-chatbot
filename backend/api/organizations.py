import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.dependencies import get_current_user, require_permission
from backend.models.organization import Organization
from backend.models.user import User
from backend.schemas.admin import OrganizationResponse, OrganizationUpdate
from backend.services.audit_service import record_event
from backend.services.authentication import revoke_user_sessions
from backend.services.authorization import Perm

router = APIRouter(tags=["Organizations"])


@router.get("/api/organizations/me", response_model=OrganizationResponse)
async def get_my_organization(current_user: User = Depends(get_current_user)):
    return current_user.organization


@router.patch("/api/organizations/me", response_model=OrganizationResponse)
async def update_my_organization(
    data: OrganizationUpdate,
    request: Request,
    actor: User = Depends(require_permission(Perm.ORGANIZATION_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    if data.is_active is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only a super admin can change this")
    org = await db.get(Organization, actor.organization_id)
    if data.name is not None:
        org.name = data.name.strip()
        record_event(db, "organization.updated", request=request, actor_user_id=actor.id,
                     organization_id=org.id, target_type="organization", target_id=org.id,
                     details={"name": True})
        await db.commit()
    return org


@router.get("/api/admin/organizations", response_model=list[OrganizationResponse])
async def list_organizations(
    actor: User = Depends(require_permission(Perm.ORGANIZATIONS_MANAGE_ALL)),
    db: AsyncSession = Depends(get_db),
):
    return (await db.execute(select(Organization).order_by(Organization.created_at))).scalars().all()


@router.patch("/api/admin/organizations/{organization_id}", response_model=OrganizationResponse)
async def update_organization(
    organization_id: uuid.UUID,
    data: OrganizationUpdate,
    request: Request,
    actor: User = Depends(require_permission(Perm.ORGANIZATIONS_MANAGE_ALL)),
    db: AsyncSession = Depends(get_db),
):
    org = await db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    if data.is_active is False and org.id == actor.organization_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot deactivate your own organization")

    details: dict = {}
    if data.name is not None:
        org.name = data.name.strip()
        details["name"] = True
    if data.is_active is not None and data.is_active != org.is_active:
        org.is_active = data.is_active
        details["is_active"] = data.is_active
        if not data.is_active:
            user_ids = (await db.execute(select(User.id).where(User.organization_id == org.id))).scalars().all()
            for uid in user_ids:
                await revoke_user_sessions(db, uid, "organization_deactivated")
    if details:
        record_event(db, "organization.updated", request=request, actor_user_id=actor.id,
                     organization_id=org.id, target_type="organization", target_id=org.id, details=details)
        await db.commit()
    return org
