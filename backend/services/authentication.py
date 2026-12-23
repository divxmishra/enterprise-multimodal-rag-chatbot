"""Login sessions: issue, rotate (refresh), revoke."""
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import settings
from backend.models.token import SessionRecord
from backend.models.user import User
from backend.utils.hashing import sha256_hex
from backend.utils.rate_limit import client_ip
from backend.utils.security import create_access_token, create_refresh_token, decode_token


@dataclass
class IssuedTokens:
    access_token: str
    refresh_token: str
    session_id: uuid.UUID


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _unauthorized(detail: str = "Invalid or expired session") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


async def create_session(db: AsyncSession, user: User, request: Request) -> IssuedTokens:
    session_id = uuid.uuid4()
    refresh_token, jti = create_refresh_token(str(user.id), str(session_id))
    db.add(
        SessionRecord(
            id=session_id,
            user_id=user.id,
            refresh_jti_hash=sha256_hex(jti),
            user_agent=(request.headers.get("user-agent") or "")[:255] or None,
            ip_address=client_ip(request),
            expires_at=_now() + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
        )
    )
    return IssuedTokens(create_access_token(str(user.id), str(session_id)), refresh_token, session_id)


async def rotate_session(db: AsyncSession, refresh_token: str) -> tuple[User, IssuedTokens]:
    """Swap a refresh token for a new pair. Replaying an old refresh token kills the session."""
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
        session_id = uuid.UUID(payload["sid"])
        user_id = uuid.UUID(payload["sub"])
        jti = payload["jti"]
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise _unauthorized()

    record = await db.get(SessionRecord, session_id, with_for_update=True)
    if record is None or record.user_id != user_id or record.revoked_at is not None or record.expires_at <= _now():
        raise _unauthorized()

    if record.refresh_jti_hash != sha256_hex(jti):
        # An already-used refresh token came back: assume theft and end the session.
        record.revoked_at = _now()
        record.revoked_reason = "refresh_reuse"
        await db.commit()
        raise _unauthorized()

    user = await db.get(User, user_id)
    if user is None or not user.is_active or not user.organization.is_active:
        raise _unauthorized()

    new_refresh, new_jti = create_refresh_token(str(user.id), str(session_id))
    record.refresh_jti_hash = sha256_hex(new_jti)
    record.last_used_at = _now()
    return user, IssuedTokens(create_access_token(str(user.id), str(session_id)), new_refresh, session_id)


async def revoke_session(db: AsyncSession, session_id: uuid.UUID, reason: str) -> None:
    await db.execute(
        update(SessionRecord)
        .where(SessionRecord.id == session_id, SessionRecord.revoked_at.is_(None))
        .values(revoked_at=_now(), revoked_reason=reason)
    )


async def revoke_user_sessions(
    db: AsyncSession, user_id: uuid.UUID, reason: str, except_session: uuid.UUID | None = None
) -> None:
    stmt = (
        update(SessionRecord)
        .where(SessionRecord.user_id == user_id, SessionRecord.revoked_at.is_(None))
        .values(revoked_at=_now(), revoked_reason=reason)
    )
    if except_session is not None:
        stmt = stmt.where(SessionRecord.id != except_session)
    await db.execute(stmt)


async def session_is_active(db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(SessionRecord.id).where(
            SessionRecord.id == session_id,
            SessionRecord.user_id == user_id,
            SessionRecord.revoked_at.is_(None),
            SessionRecord.expires_at > _now(),
        )
    )
    return result.scalar_one_or_none() is not None


def session_id_from_refresh(refresh_token: str) -> uuid.UUID | None:
    """Best-effort read of the session id, for logout with an expired or odd token."""
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
        return uuid.UUID(payload["sid"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None
