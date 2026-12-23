from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.config import settings
from backend.database import engine

router = APIRouter(prefix="/api/health", tags=["Health"])

VERSION = "0.2.0"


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
