from fastapi import APIRouter, Depends

from backend.dependencies import get_current_user
from backend.models.user import User
from backend.schemas.auth import UserResponse
from backend.dependencies import require_roles
from backend.models.user import UserRole


router = APIRouter(
    prefix="/api/users",
    tags=["Users"]
)


@router.get(
    "/me",
    response_model=UserResponse
)
async def get_my_profile(
    current_user: User = Depends(get_current_user)
):
    return current_user
from backend.dependencies import require_roles
from backend.models.user import UserRole


@router.get("/hr-test")
async def hr_test(
    current_user: User = Depends(
        require_roles(UserRole.HR, UserRole.ADMIN)
    )
):
    return {
        "message": "HR/Admin access granted",
        "role": current_user.role.value
    }