"""User management, roles and audit logs for administrators."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.dependencies import require_permission
from backend.models.audit import AuditLog
from backend.models.organization import Department, Organization
from backend.models.permission import Role, UserRole
from backend.models.user import User
from backend.schemas.admin import AdminUserCreate, AdminUserUpdate, AuditLogResponse, RoleResponse
from backend.schemas.auth import UserResponse
from backend.services.audit_service import record_event
from backend.services.authentication import revoke_user_sessions
from backend.services.authorization import (
    ROLE_DESCRIPTIONS,
    Perm,
    RoleName,
    assignable_roles,
    can_manage_user,
    can_view_user,
    has_permission,
    has_role,
    is_super_admin,
    load_roles,
)
from backend.utils.security import hash_password

router = APIRouter(prefix="/api/admin", tags=["Administration"])


def _not_found(what: str = "User") -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


def _forbidden(detail: str = "You do not have permission to perform this action") -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


async def _department_in_org(db: AsyncSession, department_id: uuid.UUID, org_id: uuid.UUID) -> Department:
    dept = await db.get(Department, department_id)
    if dept is None or dept.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Department not found in this organization")
    return dept


async def _other_active_org_admins(db: AsyncSession, target: User) -> int:
    stmt = (
        select(func.count())
        .select_from(User)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            User.organization_id == target.organization_id,
            User.id != target.id,
            User.is_active.is_(True),
            Role.name == RoleName.ORG_ADMIN.value,
        )
    )
    return (await db.execute(stmt)).scalar_one()


def _check_roles_allowed(actor: User, roles: list[RoleName]) -> None:
    if not has_permission(actor, Perm.ROLES_ASSIGN):
        raise _forbidden()
    not_allowed = set(roles) - assignable_roles(actor)
    if not_allowed:
        raise _forbidden(f"You cannot assign: {', '.join(sorted(r.value for r in not_allowed))}")


# ---------- users ----------

@router.get("/users", response_model=list[UserResponse])
async def list_users(
    organization_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=100),
    is_active: bool | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(require_permission(Perm.USERS_READ)),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(User)
    if is_super_admin(actor):
        if organization_id:
            stmt = stmt.where(User.organization_id == organization_id)
    else:
        stmt = stmt.where(User.organization_id == actor.organization_id)
        if not has_role(actor, RoleName.ORG_ADMIN):
            # Department admin: own department only.
            if actor.department_id is None:
                stmt = stmt.where(User.id == actor.id)
            else:
                stmt = stmt.where(User.department_id == actor.department_id)
    if department_id:
        stmt = stmt.where(User.department_id == department_id)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.name.ilike(like), User.email.ilike(like)))
    stmt = stmt.order_by(User.created_at.desc()).limit(limit).offset(offset)
    users = (await db.execute(stmt)).unique().scalars().all()
    return [UserResponse.from_user(u) for u in users]


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: uuid.UUID,
    actor: User = Depends(require_permission(Perm.USERS_READ)),
    db: AsyncSession = Depends(get_db),
):
    target = await db.get(User, user_id)
    if target is None or not can_view_user(actor, target):
        raise _not_found()
    return UserResponse.from_user(target)


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: AdminUserCreate,
    request: Request,
    actor: User = Depends(require_permission(Perm.USERS_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    org_id = actor.organization_id
    if data.organization_id and data.organization_id != actor.organization_id:
        if not is_super_admin(actor):
            raise _forbidden("You can only create users in your own organization")
        org = await db.get(Organization, data.organization_id)
        if org is None:
            raise _not_found("Organization")
        org_id = org.id

    _check_roles_allowed(actor, data.roles)
    if data.department_id:
        await _department_in_org(db, data.department_id, org_id)
    elif RoleName.DEPT_ADMIN in data.roles:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A department admin needs a department")

    email = str(data.email).strip().lower()
    if (await db.execute(select(User.id).where(User.email == email))).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        organization_id=org_id,
        department_id=data.department_id,
        name=data.name.strip(),
        email=email,
        hashed_password=hash_password(data.password),
        designation=data.designation.strip(),
        is_active=True,
        is_verified=False,
    )
    user.roles = await load_roles(db, data.roles)
    db.add(user)
    await db.flush()
    record_event(db, "user.created", request=request, actor_user_id=actor.id, organization_id=org_id,
                 target_type="user", target_id=user.id, details={"roles": sorted(r.value for r in data.roles)})
    await db.commit()
    return UserResponse.from_user(await db.get(User, user.id, populate_existing=True))


@router.patch("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: uuid.UUID,
    data: AdminUserUpdate,
    request: Request,
    actor: User = Depends(require_permission(Perm.USERS_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    target = await db.get(User, user_id)
    if target is None or not can_manage_user(actor, target):
        raise _not_found()
    if target.is_demo and not is_super_admin(actor):
        raise _not_found()
    if has_role(target, RoleName.SUPER_ADMIN) and not is_super_admin(actor):
        raise _forbidden("Only a super admin can modify a super admin")

    audit_details: dict = {}

    if data.name is not None:
        target.name = data.name.strip()
        audit_details["name"] = True
    if data.designation is not None:
        target.designation = data.designation.strip()
        audit_details["designation"] = True

    if data.clear_department:
        target.department_id = None
        audit_details["department_id"] = None
    elif data.department_id is not None:
        await _department_in_org(db, data.department_id, target.organization_id)
        target.department_id = data.department_id
        audit_details["department_id"] = str(data.department_id)

    old_roles = set(target.role_names)
    new_roles = old_roles
    if data.roles is not None:
        _check_roles_allowed(actor, data.roles)
        # A non-super admin may not strip roles they could not have granted.
        if (old_roles - {r.value for r in assignable_roles(actor)}) and not is_super_admin(actor):
            raise _forbidden()
        new_roles = {r.value for r in data.roles}

    will_be_active = target.is_active if data.is_active is None else data.is_active
    if target.id == actor.id and not will_be_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot deactivate yourself")

    loses_org_admin = RoleName.ORG_ADMIN.value in old_roles and target.is_active and (
        RoleName.ORG_ADMIN.value not in new_roles or not will_be_active
    )
    if loses_org_admin and await _other_active_org_admins(db, target) == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="An organization must keep at least one active org admin"
        )

    if RoleName.DEPT_ADMIN.value in new_roles and target.department_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A department admin needs a department")

    if new_roles != old_roles:
        target.roles = await load_roles(db, [RoleName(r) for r in new_roles])
        record_event(db, "user.roles_changed", request=request, actor_user_id=actor.id,
                     organization_id=target.organization_id, target_type="user", target_id=target.id,
                     details={"from": sorted(old_roles), "to": sorted(new_roles)})

    if data.is_active is not None and data.is_active != target.is_active:
        target.is_active = data.is_active
        if not data.is_active:
            await revoke_user_sessions(db, target.id, "deactivated")
        record_event(db, "user.deactivated" if not data.is_active else "user.reactivated", request=request,
                     actor_user_id=actor.id, organization_id=target.organization_id,
                     target_type="user", target_id=target.id)

    if audit_details:
        record_event(db, "user.updated", request=request, actor_user_id=actor.id,
                     organization_id=target.organization_id, target_type="user", target_id=target.id,
                     details=audit_details)
    await db.commit()
    return UserResponse.from_user(await db.get(User, target.id, populate_existing=True))


# ---------- roles ----------

@router.get("/roles", response_model=list[RoleResponse])
async def list_roles(
    actor: User = Depends(require_permission(Perm.USERS_READ)),
    db: AsyncSession = Depends(get_db),
):
    roles = (await db.execute(select(Role).order_by(Role.id))).scalars().all()
    return [
        RoleResponse(
            name=r.name,
            description=ROLE_DESCRIPTIONS.get(RoleName(r.name), r.description),
            permissions=sorted(p.code for p in r.permissions),
        )
        for r in roles
    ]


# ---------- audit ----------

@router.get("/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    action: str | None = Query(default=None, max_length=80),
    organization_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(require_permission(Perm.AUDIT_READ)),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(AuditLog)
    if is_super_admin(actor):
        if organization_id:
            stmt = stmt.where(AuditLog.organization_id == organization_id)
    else:
        stmt = stmt.where(AuditLog.organization_id == actor.organization_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    stmt = stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
    return (await db.execute(stmt)).scalars().all()
