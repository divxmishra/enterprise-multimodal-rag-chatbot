import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.dependencies import require_permission
from backend.models.organization import Department, Organization
from backend.models.user import User
from backend.schemas.admin import DepartmentCreate, DepartmentResponse, DepartmentUpdate
from backend.services.audit_service import record_event
from backend.services.authorization import Perm, can_access_org, is_super_admin

router = APIRouter(prefix="/api/departments", tags=["Departments"])


async def _target_org(db: AsyncSession, actor: User, organization_id: uuid.UUID | None) -> uuid.UUID:
    if organization_id is None or organization_id == actor.organization_id:
        return actor.organization_id
    if not is_super_admin(actor) or await db.get(Organization, organization_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return organization_id


async def _get_department(db: AsyncSession, actor: User, department_id: uuid.UUID) -> Department:
    dept = await db.get(Department, department_id)
    if dept is None or not can_access_org(actor, dept.organization_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    return dept


def _conflict() -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A department with this name already exists")


@router.get("", response_model=list[DepartmentResponse])
async def list_departments(
    organization_id: uuid.UUID | None = None,
    actor: User = Depends(require_permission(Perm.DEPARTMENTS_READ)),
    db: AsyncSession = Depends(get_db),
):
    org_id = await _target_org(db, actor, organization_id)
    stmt = select(Department).where(Department.organization_id == org_id).order_by(Department.name)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
async def create_department(
    data: DepartmentCreate,
    request: Request,
    organization_id: uuid.UUID | None = None,
    actor: User = Depends(require_permission(Perm.DEPARTMENTS_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    org_id = await _target_org(db, actor, organization_id)
    dept = Department(organization_id=org_id, name=data.name.strip(), description=data.description)
    db.add(dept)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _conflict()
    record_event(db, "department.created", request=request, actor_user_id=actor.id, organization_id=org_id,
                 target_type="department", target_id=dept.id, details={"name": dept.name})
    await db.commit()
    return dept


@router.patch("/{department_id}", response_model=DepartmentResponse)
async def update_department(
    department_id: uuid.UUID,
    data: DepartmentUpdate,
    request: Request,
    actor: User = Depends(require_permission(Perm.DEPARTMENTS_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    dept = await _get_department(db, actor, department_id)
    if data.name is not None:
        dept.name = data.name.strip()
    if data.description is not None:
        dept.description = data.description
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _conflict()
    record_event(db, "department.updated", request=request, actor_user_id=actor.id,
                 organization_id=dept.organization_id, target_type="department", target_id=dept.id)
    await db.commit()
    await db.refresh(dept)
    return dept


@router.delete("/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_department(
    department_id: uuid.UUID,
    request: Request,
    actor: User = Depends(require_permission(Perm.DEPARTMENTS_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    dept = await _get_department(db, actor, department_id)
    record_event(db, "department.deleted", request=request, actor_user_id=actor.id,
                 organization_id=dept.organization_id, target_type="department", target_id=dept.id,
                 details={"name": dept.name})
    await db.delete(dept)
    await db.commit()
