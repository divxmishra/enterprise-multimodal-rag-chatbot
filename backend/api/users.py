from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.dependencies import get_current_session_id, get_current_user, require_non_demo
from backend.models.user import User
from backend.schemas.auth import PasswordChange, ProfileUpdate, UserResponse
from backend.services.audit_service import record_event
from backend.services.authentication import revoke_user_sessions
from backend.utils.rate_limit import limiter
from backend.utils.security import hash_password, verify_password

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
async def get_my_profile(current_user: User = Depends(get_current_user)):
    return UserResponse.from_user(current_user)


@router.patch("/me", response_model=UserResponse)
async def update_my_profile(
    data: ProfileUpdate,
    request: Request,
    current_user: User = Depends(require_non_demo),
    db: AsyncSession = Depends(get_db),
):
    changed = {}
    if data.name is not None:
        current_user.name = data.name.strip()
        changed["name"] = True
    if data.designation is not None:
        current_user.designation = data.designation.strip()
        changed["designation"] = True
    if changed:
        record_event(db, "user.profile_updated", request=request, actor_user_id=current_user.id,
                     organization_id=current_user.organization_id, target_type="user",
                     target_id=current_user.id, details={"fields": sorted(changed)})
        await db.commit()
    return UserResponse.from_user(current_user)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_my_password(
    data: PasswordChange,
    request: Request,
    current_user: User = Depends(require_non_demo),
    ids=Depends(get_current_session_id),
    db: AsyncSession = Depends(get_db),
):
    """Change password and sign out every other session."""
    limiter.hit(f"password:{current_user.id}", 5, 300)
    if not verify_password(data.current_password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if data.new_password == data.current_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New password must be different")

    current_user.hashed_password = hash_password(data.new_password)
    _, session_id = ids
    await revoke_user_sessions(db, current_user.id, "password_changed", except_session=session_id)
    record_event(db, "user.password_changed", request=request, actor_user_id=current_user.id,
                 organization_id=current_user.organization_id, target_type="user", target_id=current_user.id)
    await db.commit()
