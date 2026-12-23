import uuid

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.user import User
from backend.services.authentication import session_is_active
from backend.services.authorization import Perm, has_permission
from backend.utils.security import decode_token

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"}
    )


async def get_current_session_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> tuple[uuid.UUID, uuid.UUID]:
    if credentials is None:
        raise _unauthorized("Login required")
    try:
        payload = decode_token(credentials.credentials, expected_type="access")
        return uuid.UUID(payload["sub"]), uuid.UUID(payload["sid"])
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        raise _unauthorized("Invalid or expired token")


async def get_current_user(
    ids: tuple[uuid.UUID, uuid.UUID] = Depends(get_current_session_id),
    db: AsyncSession = Depends(get_db),
) -> User:
    user_id, session_id = ids
    user = await db.get(User, user_id)
    if user is None or not user.is_active or not user.organization.is_active:
        raise _unauthorized("User not found or inactive")
    # Checking the session on every request makes logout and deactivation take effect at once.
    if not await session_is_active(db, session_id, user_id):
        raise _unauthorized("Session has ended")
    return user


def require_permission(*perms: Perm):
    """Allow the request only if the user holds every listed permission."""

    async def checker(current_user: User = Depends(get_current_user)) -> User:
        if not all(has_permission(current_user, p) for p in perms):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource",
            )
        return current_user

    return checker


async def require_non_demo(current_user: User = Depends(get_current_user)) -> User:
    if current_user.is_demo:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not available in the demo account")
    return current_user
