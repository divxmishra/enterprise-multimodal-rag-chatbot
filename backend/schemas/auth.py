from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, ConfigDict


# 1. User Registration
class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    designation: str = Field(min_length=2, max_length=100)


# 2. User Login
class UserLogin(BaseModel):
    email: EmailStr
    password: str


# 3. User Information Returned by API
class UserResponse(BaseModel):
    id: UUID
    name: str
    email: EmailStr
    designation: str
    role: str
    is_active: bool
    is_verified: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# 4. Login Token Response
class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"