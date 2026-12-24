"""Test setup: a separate `<db>_test` database, migrated from scratch on every run.

Run inside the API container:  docker compose exec api pytest
"""
import asyncio
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

# ---- point the app at the test database BEFORE anything imports backend.* ----
_base_url = os.environ.get("DATABASE_URL", "")
if not _base_url:
    raise RuntimeError("DATABASE_URL must be set (run the tests inside the api container).")
_parts = urlsplit(_base_url)
_test_db_name = _parts.path.lstrip("/") + "_test"
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or urlunsplit(_parts._replace(path="/" + _test_db_name))
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "test"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["DEMO_ENABLED"] = "true"
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-that-is-long-enough-for-hs256")
os.environ["LOCAL_STORAGE_DIR"] = "/tmp/rag-test-uploads"
os.environ["S3_BUCKET"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["WORKER_ENABLED"] = "false"

import asyncpg  # noqa: E402
import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _plain(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


async def _ensure_test_database() -> None:
    admin = await asyncpg.connect(_plain(_base_url))
    try:
        exists = await admin.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", _test_db_name)
        if not exists:
            await admin.execute(f'CREATE DATABASE "{_test_db_name}"')
    finally:
        await admin.close()


def _alembic(*args: str) -> None:
    subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=os.environ, check=True,
                   stdout=subprocess.DEVNULL)


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    asyncio.run(_ensure_test_database())
    # Down then up: proves both directions of every migration work.
    _alembic("downgrade", "base")
    _alembic("upgrade", "head")
    yield


@pytest.fixture(autouse=True)
async def clean_tables():
    """Remove everything except the seeded roles, permissions and demo data."""
    from backend.utils.rate_limit import limiter

    conn = await asyncpg.connect(_plain(TEST_DATABASE_URL))
    try:
        await conn.execute("TRUNCATE audit_logs, session_records, documents, conversations CASCADE")
        await conn.execute("DELETE FROM users WHERE NOT is_demo")
        await conn.execute("DELETE FROM organizations WHERE NOT is_demo")
        await conn.execute("UPDATE organizations SET is_active = true")
        await conn.execute("UPDATE users SET is_active = true")
    finally:
        await conn.close()
    limiter.reset()
    limiter.enabled = False
    from backend.services import gemini

    gemini.set_ai(FakeAI())
    yield


@pytest.fixture
async def client():
    from backend.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def make_client():
    """Factory for extra independent clients (separate cookie jars)."""
    from backend.main import app

    clients: list[AsyncClient] = []

    def _make() -> AsyncClient:
        c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        clients.append(c)
        return c

    yield _make
    for c in clients:
        await c.aclose()


# ---------- helpers used by the tests ----------

PASSWORD = "Correct-Horse-9"


async def register(client: AsyncClient, email: str, org: str | None = None, name: str = "Test User") -> dict:
    body = {"name": name, "email": email, "password": PASSWORD, "designation": "Engineer"}
    if org:
        body["organization_name"] = org
    r = await client.post("/api/auth/register", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def sql(query: str, *args):
    conn = await asyncpg.connect(_plain(TEST_DATABASE_URL))
    try:
        return await conn.fetch(query, *args)
    finally:
        await conn.close()


async def make_super_admin(client: AsyncClient, email: str) -> str:
    """Register a user, grant super_admin directly in the DB, log in again, return token."""
    await register(client, email, org="Platform Org")
    await sql(
        "INSERT INTO user_roles (user_id, role_id) "
        "SELECT u.id, r.id FROM users u, roles r WHERE u.email = $1 AND r.name = 'super_admin'",
        email,
    )
    r = await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


# ---------- fake Gemini: deterministic, offline ----------

import hashlib  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402


def fake_vector(text: str, dim: int = 768) -> list[float]:
    """Hashed bag of words: texts that share words get similar vectors."""
    vec = [0.0] * dim
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if len(word) < 3:
            continue
        h = int(hashlib.md5(word.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class FakeAI:
    embedding_model = "gemini-embedding-001@768"

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.answer: str | None = None

    async def generate(self, prompt, *, system=None, media=None, temperature=0.2, max_tokens=2048, json_mode=False):
        self.calls.append({"prompt": prompt, "system": system, "media": media is not None, "json": json_mode})
        if media is not None:
            data, mime = media
            if mime.startswith("audio/"):
                return "Speaker 1: The quarterly town hall covered the new remote work policy."
            if mime == "application/pdf":
                return "=== Page 1 ===\nScanned invoice total is 4200 rupees."
            return "Whiteboard notes: launch date is March 3."
        if json_mode:  # rerank request: score passages by word overlap with the question
            import json

            question = set(re.findall(r"[a-z0-9]{3,}", prompt.split("\n", 1)[0].lower()))
            scores = []
            for pid, body in re.findall(r'<passage id="(\d+)">(.*?)</passage>', prompt, re.S):
                overlap = len(question & set(re.findall(r"[a-z0-9]{3,}", body.lower())))
                scores.append({"id": int(pid), "score": min(10, overlap * 3)})
            return json.dumps({"scores": scores})
        if self.answer is not None:
            return self.answer
        return "According to the documents, this is covered in the first source [S1]."

    async def embed(self, texts, task_type):
        self.calls.append({"embed": len(texts), "task": task_type})
        return [fake_vector(t) for t in texts]


@pytest.fixture
def fake_ai():
    from backend.services import gemini

    ai = FakeAI()
    gemini.set_ai(ai)
    return ai


async def process_jobs() -> int:
    from backend.database import AsyncSessionLocal
    from backend.workers.ingestion_tasks import run_pending_jobs

    return await run_pending_jobs(AsyncSessionLocal)
