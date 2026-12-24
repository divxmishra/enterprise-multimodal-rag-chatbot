from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.config import settings
from backend.database import engine

router = APIRouter(prefix="/api/health", tags=["Health"])

VERSION = "0.3.2"


@router.get("")
async def health_check():
    return {"status": "healthy", "application": settings.APP_NAME, "version": VERSION}


@router.get("/database")
async def database_health():
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            has_vector = (
                await conn.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'"))
            ).scalar_one_or_none() is not None
    except Exception:
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "PostgreSQL"})
    return {"status": "connected", "database": "PostgreSQL", "pgvector": has_vector}


_storage_check: dict = {"at": None, "ok": False}


@router.get("/services")
async def services_health():
    """Which external services are configured (never returns secrets or bucket names)."""
    from backend.services.gemini import get_ai
    from backend.services.storage import StorageNotConfigured, get_storage

    try:
        storage = get_storage()
        import time

        # Cached: each check is a billable request on some providers' free quotas.
        if _storage_check["at"] is None or time.monotonic() - _storage_check["at"] > 300:
            _storage_check.update(at=time.monotonic(), ok=await storage.check())
        storage_status = {"configured": True, "backend": storage.name, "reachable": _storage_check["ok"]}
        if not _storage_check["ok"] and getattr(storage, "last_error", None):
            storage_status["error"] = storage.last_error
    except StorageNotConfigured:
        storage_status = {"configured": False, "backend": None, "reachable": False}
    ai = get_ai() is not None
    return {
        "storage": storage_status,
        "gemini": {"configured": ai, "chat_model": settings.GEMINI_CHAT_MODEL if ai else None},
    }


_ai_check: dict = {"at": None, "result": None}


@router.get("/ai")
async def ai_health():
    """Make one tiny Gemini call (cached 10 minutes) and report the outcome. Never returns the key."""
    import time

    from backend.services.gemini import AIError, get_ai, interactive

    ai = get_ai()
    if ai is None:
        return {"configured": False}
    if _ai_check["at"] is None or time.monotonic() - _ai_check["at"] > 600:
        interactive.set(True)
        started = time.monotonic()
        try:
            await ai.generate("Reply with the single word OK.", temperature=0.0, max_tokens=256)
            result = {"generate": "ok"}
        except AIError as exc:
            result = {"generate": "error", "error": str(exc)[:300]}
        try:
            await ai.embed(["health check"], "RETRIEVAL_QUERY")
            result["embed"] = "ok"
        except AIError as exc:
            result["embed"] = "error"
            result["embed_error"] = str(exc)[:300]
        result["seconds"] = round(time.monotonic() - started, 1)
        _ai_check.update(at=time.monotonic(), result=result)
    return {"configured": True, "chat_model": settings.GEMINI_CHAT_MODEL, **_ai_check["result"]}
