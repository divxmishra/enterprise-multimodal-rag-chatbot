from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from backend.config import settings
from backend.database import engine
from backend.api.auth import router as auth_router
from backend.api.users import router as users_router

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()

app = FastAPI(title=settings.APP_NAME, version="0.1.0", lifespan=lifespan, debug=settings.DEBUG)
app.include_router(auth_router)
app.include_router(users_router)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.ALLOWED_ORIGINS.split(',') if o.strip()], allow_credentials=True, allow_methods=['GET','POST','PUT','PATCH','DELETE'], allow_headers=['Authorization','Content-Type'])

@app.get('/api/health')
async def health_check():
    return {'status':'healthy','application':settings.APP_NAME,'version':'0.1.0'}

@app.get('/api/health/database')
async def database_health():
    async with engine.connect() as conn:
        await conn.execute(text('SELECT 1'))
    return {'status':'connected','database':'PostgreSQL'}

@app.get('/')
async def serve_frontend():
    return FileResponse(FRONTEND_DIR / 'index.html')

app.mount('/static',StaticFiles(directory=FRONTEND_DIR),name='static')
