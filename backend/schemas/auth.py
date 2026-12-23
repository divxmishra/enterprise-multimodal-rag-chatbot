from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    designation: str = Field(min_length=2, max_length=100)
    organization_name: str | None = Field(default=None, min_length=2, max_length=150)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class OrganizationBrief(BaseModel):
    id: UUID
    name: str
    slug: str
    is_demo: bool

    model_config = ConfigDict(from_attributes=True)


class DepartmentBrief(BaseModel):
    id: UUID
    name: str

    model_config = ConfigDict(from_attributes=True)


class UserResponse(BaseModel):
    id: UUID
    name: str
    email: str
    designation: str
    roles: list[str]
    permissions: list[str]
    organization: OrganizationBrief
    department: DepartmentBrief | None
    is_active: bool
    is_verified: bool
    is_demo: bool
    last_login_at: datetime | None
    created_at: datetime

    @classmethod
    def from_user(cls, user) -> "UserResponse":
        from backend.services.authorization import DEMO_DENIED

        perms = user.permission_codes
        if user.is_demo:
            perms = perms - {p.value for p in DEMO_DENIED}
        return cls(
            id=user.id,
            name=user.name,
            email=user.email,
            designation=user.designation,
            roles=user.role_names,
            permissions=sorted(perms),
            organization=OrganizationBrief.model_validate(user.organization),
            department=DepartmentBrief.model_validate(user.department) if user.department else None,
            is_active=user.is_active,
            is_verified=user.is_verified,
            is_demo=user.is_demo,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
        )


class TokenResponse(BaseModel):
    """The refresh token is never in the body: it is set as an HttpOnly cookie."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    designation: str | None = Field(default=None, min_length=2, max_length=100)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
