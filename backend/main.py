from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.api.admin import router as admin_router
from backend.api.auth import router as auth_router
from backend.api.chat import router as chat_router
from backend.api.chat import search_router
from backend.api.departments import router as departments_router
from backend.api.documents import jobs_router
from backend.api.documents import router as documents_router
from backend.api.health import VERSION
from backend.api.health import router as health_router
from backend.api.organizations import router as organizations_router
from backend.api.users import router as users_router
from backend.config import settings
from backend.database import engine
from backend.middleware import SecurityHeadersMiddleware
from backend.workers import worker

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    worker.start()
    yield
    await worker.stop()
    await engine.dispose()


app = FastAPI(title=settings.APP_NAME, version=VERSION, lifespan=lifespan, debug=settings.DEBUG)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

for router in (
    health_router, auth_router, users_router, admin_router, organizations_router, departments_router,
    documents_router, jobs_router, chat_router, search_router,
):
    app.include_router(router)


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
async def serve_frontend():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.api_route("/login", methods=["GET", "HEAD"], include_in_schema=False)
async def serve_login():
    return FileResponse(FRONTEND_DIR / "login.html")


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
