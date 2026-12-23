"""Central authorization: the role/permission catalogue and scope rules.

Deny by default: a user can do something only if one of their roles grants the permission
AND the target is inside their scope (organization, and department for department admins).
Cross-organization lookups return 404 rather than 403 so other tenants' ids can't be probed.
"""
import uuid
from collections.abc import Iterable
from enum import Enum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.permission import Role
from backend.models.user import User


class RoleName(str, Enum):
    SUPER_ADMIN = "super_admin"
    ORG_ADMIN = "org_admin"
    DEPT_ADMIN = "dept_admin"
    EMPLOYEE = "employee"


class Perm(str, Enum):
    ORGANIZATIONS_MANAGE_ALL = "organizations:manage_all"
    ORGANIZATION_MANAGE = "organization:manage"
    USERS_READ = "users:read"
    USERS_MANAGE = "users:manage"
    ROLES_ASSIGN = "roles:assign"
    DEPARTMENTS_READ = "departments:read"
    DEPARTMENTS_MANAGE = "departments:manage"
    DOCUMENTS_READ = "documents:read"
    DOCUMENTS_UPLOAD = "documents:upload"
    DOCUMENTS_MANAGE = "documents:manage"
    CHAT_USE = "chat:use"
    AUDIT_READ = "audit:read"


PERMISSION_DESCRIPTIONS: dict[Perm, str] = {
    Perm.ORGANIZATIONS_MANAGE_ALL: "List and manage every organization on the platform",
    Perm.ORGANIZATION_MANAGE: "Manage own organization settings",
    Perm.USERS_READ: "View users within scope",
    Perm.USERS_MANAGE: "Create, update and deactivate users within the organization",
    Perm.ROLES_ASSIGN: "Assign roles to users within the organization",
    Perm.DEPARTMENTS_READ: "View departments of own organization",
    Perm.DEPARTMENTS_MANAGE: "Create, rename and delete departments",
    Perm.DOCUMENTS_READ: "Read documents the user is permitted to see",
    Perm.DOCUMENTS_UPLOAD: "Upload documents",
    Perm.DOCUMENTS_MANAGE: "Manage documents and their permissions within scope",
    Perm.CHAT_USE: "Use the AI chat",
    Perm.AUDIT_READ: "Read audit logs within scope",
}

ROLE_DESCRIPTIONS: dict[RoleName, str] = {
    RoleName.SUPER_ADMIN: "Platform administrator across all organizations",
    RoleName.ORG_ADMIN: "Administrator of one organization",
    RoleName.DEPT_ADMIN: "Administrator of one department",
    RoleName.EMPLOYEE: "Regular employee",
}

_EMPLOYEE = {Perm.DEPARTMENTS_READ, Perm.DOCUMENTS_READ, Perm.DOCUMENTS_UPLOAD, Perm.CHAT_USE}
_DEPT_ADMIN = _EMPLOYEE | {Perm.USERS_READ, Perm.DOCUMENTS_MANAGE}
_ORG_ADMIN = _DEPT_ADMIN | {
    Perm.ORGANIZATION_MANAGE,
    Perm.USERS_MANAGE,
    Perm.ROLES_ASSIGN,
    Perm.DEPARTMENTS_MANAGE,
    Perm.AUDIT_READ,
}

ROLE_PERMISSIONS: dict[RoleName, set[Perm]] = {
    RoleName.SUPER_ADMIN: set(Perm),
    RoleName.ORG_ADMIN: _ORG_ADMIN,
    RoleName.DEPT_ADMIN: _DEPT_ADMIN,
    RoleName.EMPLOYEE: _EMPLOYEE,
}

# Demo (Explore) users can look around but never change anything.
DEMO_DENIED: set[Perm] = {
    Perm.DOCUMENTS_UPLOAD,
    Perm.DOCUMENTS_MANAGE,
    Perm.USERS_MANAGE,
    Perm.ROLES_ASSIGN,
    Perm.DEPARTMENTS_MANAGE,
    Perm.ORGANIZATION_MANAGE,
}


def has_role(user: User, role: RoleName) -> bool:
    return role.value in user.role_names


def is_super_admin(user: User) -> bool:
    return has_role(user, RoleName.SUPER_ADMIN)


def has_permission(user: User, perm: Perm) -> bool:
    if not user.is_active:
        return False
    if user.is_demo and perm in DEMO_DENIED:
        return False
    return perm.value in user.permission_codes


def can_access_org(user: User, organization_id: uuid.UUID) -> bool:
    return is_super_admin(user) or user.organization_id == organization_id


def can_view_user(actor: User, target: User) -> bool:
    if actor.id == target.id:
        return True
    if not has_permission(actor, Perm.USERS_READ):
        return False
    if is_super_admin(actor):
        return True
    if actor.organization_id != target.organization_id:
        return False
    if has_role(actor, RoleName.ORG_ADMIN):
        return True
    # Department admins see only their own department.
    return actor.department_id is not None and actor.department_id == target.department_id


def can_manage_user(actor: User, target: User) -> bool:
    if not has_permission(actor, Perm.USERS_MANAGE):
        return False
    return can_access_org(actor, target.organization_id)


def assignable_roles(actor: User) -> set[RoleName]:
    if is_super_admin(actor):
        return set(RoleName)
    if has_permission(actor, Perm.ROLES_ASSIGN):
        return {RoleName.ORG_ADMIN, RoleName.DEPT_ADMIN, RoleName.EMPLOYEE}
    return set()


async def load_roles(db: AsyncSession, names: Iterable[RoleName]) -> list[Role]:
    wanted = {RoleName(n).value for n in names}
    roles = list((await db.execute(select(Role).where(Role.name.in_(wanted)))).scalars())
    if len(roles) != len(wanted):
        raise RuntimeError("Roles are missing from the database; run `alembic upgrade head`.")
    return roles
