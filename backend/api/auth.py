import re
import secrets
import uuid
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import settings
from backend.database import get_db
from backend.dependencies import get_current_user
from backend.models.organization import Organization
from backend.models.user import User
from backend.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse
from backend.services.audit_service import record_event
from backend.services.authentication import (
    IssuedTokens,
    create_session,
    revoke_session,
    revoke_user_sessions,
    rotate_session,
    session_id_from_refresh,
)
from backend.services.authorization import RoleName, load_roles
from backend.utils.rate_limit import client_ip, limiter
from backend.utils.security import burn_password_check, decode_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

REFRESH_COOKIE = "refresh_token"
REFRESH_COOKIE_PATH = "/api/auth"


# ---------- helpers ----------

def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.is_production,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, httponly=True, secure=settings.is_production, samesite="strict"
    )


def _check_origin(request: Request) -> None:
    """CSRF defence for cookie-authenticated endpoints, on top of SameSite=Strict."""
    origin = request.headers.get("origin")
    if origin is None:
        return
    own_origin = f"{request.url.scheme}://{request.url.netloc}"
    if origin.rstrip("/") not in set(settings.cors_origin_list) | {own_origin}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed")


def _token_response(response: Response, user: User, tokens: IssuedTokens) -> TokenResponse:
    _set_refresh_cookie(response, tokens.refresh_token)
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(
        access_token=tokens.access_token,
        expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.from_user(user),
    )


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "org"
    return f"{base}-{secrets.token_hex(3)}"


def _normalize_email(email: str) -> str:
    return str(email).strip().lower()


async def _reload_user(db: AsyncSession, user_id) -> User:
    # Fresh load so organization, department and roles are populated for the response.
    return await db.get(User, user_id, populate_existing=True)


# ---------- endpoints ----------

@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    data: UserRegister, request: Request, response: Response, db: AsyncSession = Depends(get_db)
):
    """Open sign-up: creates a new organization with the new user as its Org Admin."""
    limiter.hit(f"register:{client_ip(request)}", settings.REGISTER_RATE_LIMIT_PER_HOUR, 3600)

    email = _normalize_email(data.email)
    if (await db.execute(select(User.id).where(User.email == email))).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    name = data.name.strip()
    org_name = (data.organization_name or f"{name}'s Organization").strip()
    org = Organization(name=org_name, slug=_slugify(org_name))
    db.add(org)
    await db.flush()

    user = User(
        organization_id=org.id,
        name=name,
        email=email,
        hashed_password=hash_password(data.password),
        designation=data.designation.strip(),
        is_active=True,
        is_verified=False,
        last_login_at=datetime.now(timezone.utc),
    )
    user.roles = await load_roles(db, [RoleName.ORG_ADMIN])
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    record_event(db, "organization.created", request=request, actor_user_id=user.id,
                 organization_id=org.id, target_type="organization", target_id=org.id)
    record_event(db, "user.registered", request=request, actor_user_id=user.id,
                 organization_id=org.id, target_type="user", target_id=user.id)
    tokens = await create_session(db, user, request)
    await db.commit()
    return _token_response(response, await _reload_user(db, user.id), tokens)


@router.post("/login", response_model=TokenResponse)
async def login_user(data: UserLogin, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    email = _normalize_email(data.email)
    ip = client_ip(request)
    limiter.hit(f"login:{ip}:{email}", settings.LOGIN_RATE_LIMIT_PER_MINUTE, 60)
    limiter.hit(f"login-ip:{ip}", settings.LOGIN_RATE_LIMIT_PER_MINUTE * 6, 60)
    # Per-account cap that holds even if an attacker rotates (or spoofs) IP addresses.
    limiter.hit(f"login-email:{email}", settings.LOGIN_RATE_LIMIT_PER_MINUTE * 4, 900)

    user = (await db.execute(select(User).where(User.email == email))).unique().scalar_one_or_none()

    if user is None or user.is_demo:
        burn_password_check(data.password)
        valid = False
    else:
        valid = verify_password(data.password, user.hashed_password)

    if not valid:
        record_event(
            db, "login.failed", request=request,
            actor_user_id=user.id if user else None,
            organization_id=user.organization_id if user else None,
            details={"email": email},
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not user.is_active or not user.organization.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive")

    user.last_login_at = datetime.now(timezone.utc)
    tokens = await create_session(db, user, request)
    record_event(db, "login.success", request=request, actor_user_id=user.id, organization_id=user.organization_id)
    await db.commit()
    return _token_response(response, await _reload_user(db, user.id), tokens)


@router.post("/demo", response_model=TokenResponse)
async def demo_login(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    """'Explore' button: a read-only session in the shared demo organization."""
    if not settings.DEMO_ENABLED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo is not available")
    limiter.hit(f"demo:{client_ip(request)}", settings.DEMO_RATE_LIMIT_PER_MINUTE, 60)

    user = (
        await db.execute(select(User).where(User.is_demo.is_(True), User.is_active.is_(True)).limit(1))
    ).unique().scalar_one_or_none()
    if user is None or not user.organization.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo is not available")

    tokens = await create_session(db, user, request)
    record_event(db, "login.demo", request=request, actor_user_id=user.id, organization_id=user.organization_id)
    await db.commit()
    return _token_response(response, user, tokens)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    _check_origin(request)
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No active session")
    try:
        user, tokens = await rotate_session(db, token)
    except HTTPException as exc:
        failed = JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        _clear_refresh_cookie(failed)
        return failed
    await db.commit()
    return _token_response(response, user, tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    """End the current session. Works with the refresh cookie, a bearer token, or both."""
    _check_origin(request)
    session_ids = set()
    if (token := request.cookies.get(REFRESH_COOKIE)) and (sid := session_id_from_refresh(token)):
        session_ids.add(sid)
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            session_ids.add(uuid.UUID(decode_token(auth[7:].strip(), expected_type="access")["sid"]))
        except (jwt.PyJWTError, KeyError, ValueError, TypeError):
            pass
    for sid in session_ids:
        await revoke_session(db, sid, "logout")
    await db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """End every session of the current user on every device."""
    await revoke_user_sessions(db, current_user.id, "logout_all")
    record_event(db, "logout.all", request=request, actor_user_id=current_user.id,
                 organization_id=current_user.organization_id)
    await db.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
