from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.user import User, UserRole
from backend.schemas.auth import UserRegister, UserResponse
from backend.utils.security import hash_password
from backend.schemas.auth import UserLogin, TokenResponse

from backend.utils.security import (
    verify_password,
    create_access_token,
    create_refresh_token,
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
async def register_user(
    user_data: UserRegister,
    db: AsyncSession = Depends(get_db)
):

    # Step 1: Normalize email
    email = str(user_data.email).lower()

    # Step 2: Check whether email already exists
    result = await db.execute(
        select(User).where(User.email == email)
    )

    existing_user = result.scalar_one_or_none()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )

    # Step 3: Hash the password
    hashed_password = hash_password(user_data.password)

    # Step 4: Create a new user
    new_user = User(
        name=user_data.name,
        email=email,
        hashed_password=hashed_password,
        designation=user_data.designation,
        role=UserRole.USER,
        is_active=True,
        is_verified=False
    )

    # Step 5: Save user in PostgreSQL
    db.add(new_user)

    try:
        await db.commit()
        await db.refresh(new_user)

    except IntegrityError:
        await db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )

    # Step 6: Return safe user information
    return UserResponse(
        id=new_user.id,
        name=new_user.name,
        email=new_user.email,
        designation=new_user.designation,
        role=new_user.role.value,
        is_active=new_user.is_active,
        is_verified=new_user.is_verified,
        created_at=new_user.created_at
    )
# ==========================================
# USER LOGIN API
# ==========================================

@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK
)
async def login_user(
    user_data: UserLogin,
    db: AsyncSession = Depends(get_db)
):

    # Step 1: Find user by email
    email = str(user_data.email).lower()

    result = await db.execute(
        select(User).where(User.email == email)
    )

    user = result.scalar_one_or_none()

    # Step 2: Verify email and password
    if user is None or not verify_password(
        user_data.password,
        user.hashed_password
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    # Step 3: Check whether account is active
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )

    # Step 4: Generate JWT tokens
    access_token = create_access_token(
        user_id=str(user.id),
        role=user.role.value
    )

    refresh_token = create_refresh_token(
        user_id=str(user.id)
    )

    # Step 5: Return tokens
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer"
    )
