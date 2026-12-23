from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from backend.services.authorization import RoleName


class AdminUserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    designation: str = Field(min_length=2, max_length=100)
    department_id: UUID | None = None
    roles: list[RoleName] = Field(default_factory=lambda: [RoleName.EMPLOYEE], min_length=1)
    # Only a super admin may create a user in another organization.
    organization_id: UUID | None = None


class AdminUserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    designation: str | None = Field(default=None, min_length=2, max_length=100)
    department_id: UUID | None = None
    clear_department: bool = False
    roles: list[RoleName] | None = Field(default=None, min_length=1)
    is_active: bool | None = None


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)


class DepartmentResponse(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    description: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrganizationResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    is_active: bool
    is_demo: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    is_active: bool | None = None


class RoleResponse(BaseModel):
    name: str
    description: str
    permissions: list[str]


class AuditLogResponse(BaseModel):
    id: UUID
    organization_id: UUID | None
    actor_user_id: UUID | None
    action: str
    target_type: str | None
    target_id: str | None
    ip_address: str | None
    details: dict
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
