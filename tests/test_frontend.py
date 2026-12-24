"""Phase 7: demo seeding, re-indexing, and frontend/backend integration checks."""
import re
from pathlib import Path

import pytest
from conftest import bearer, process_jobs, sql

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


async def test_demo_seed_then_demo_user_gets_grounded_answer(client):
    from scripts.seed_demo import seed

    assert (await seed()).startswith("Seeded 5")
    assert "already has 5" in await seed()  # idempotent
    await process_jobs()
    demo = (await client.post("/api/auth/demo")).json()["access_token"]
    docs = (await client.get("/api/documents", headers=bearer(demo))).json()
    assert docs["total"] == 5 and all(d["status"] == "ready" and not d["can_manage"] for d in docs["items"])
    conv = (await client.post("/api/chat/conversations", headers=bearer(demo), json={})).json()["id"]
    r = await client.post(f"/api/chat/conversations/{conv}/messages", headers=bearer(demo),
                          json={"content": "How many days of paid annual leave do employees get?"})
    a = r.json()["assistant_message"]
    assert a["status"] == "ok" and a["citations"][0]["document_title"] == "Leave policy"
    # Demo users still cannot change anything.
    doc_id = docs["items"][0]["id"]
    assert (await client.delete(f"/api/documents/{doc_id}", headers=bearer(demo))).status_code == 403


async def test_reindex_queues_documents_without_vectors(client):
    from backend.services import gemini
    from scripts.seed_demo import queue_reindex, seed

    gemini.set_ai(None)
    await seed()
    await process_jobs()
    assert (await sql("SELECT count(*) AS n FROM documents WHERE embedding_model IS NULL"))[0]["n"] == 5
    assert "no re-indexing" in await queue_reindex()

    from conftest import FakeAI

    gemini.set_ai(FakeAI())
    assert await queue_reindex() == "Queued 5 document(s) for re-indexing."
    assert await queue_reindex() == "Queued 0 document(s) for re-indexing."  # not queued twice
    await process_jobs()
    assert (await sql("SELECT count(*) AS n FROM document_chunks WHERE embedding IS NULL"))[0]["n"] == 0


@pytest.mark.parametrize("path", ["/", "/login", "/static/js/app.js", "/static/js/chat.js", "/static/js/uploads.js",
                                  "/static/js/admin.js", "/static/js/ui.js", "/static/js/api.js", "/static/css/style.css"])
async def test_frontend_assets_are_served(client, path):
    r = await client.get(path)
    assert r.status_code == 200 and len(r.content) > 100


def test_pages_have_no_inline_scripts_or_handlers():
    """The CSP forbids inline JavaScript; inline code would silently break in the browser."""
    for page in ("index.html", "login.html"):
        html = (FRONTEND / page).read_text(encoding="utf-8")
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html), page
        assert not re.search(r"\son[a-z]+\s*=", html), page
        assert "style=" not in html, page


def test_every_element_id_used_by_js_exists():
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    ids = set(re.findall(r'\sid="([^"]+)"', html))
    for js in ("app.js", "chat.js", "uploads.js", "admin.js"):
        used = set(re.findall(r"\$\('([^']+)'\)", (FRONTEND / "js" / js).read_text(encoding="utf-8")))
        missing = used - ids
        assert not missing, f"{js} uses missing ids: {missing}"


def test_frontend_never_uses_inner_html_or_stores_tokens():
    for js in (FRONTEND / "js").glob("*.js"):
        code = js.read_text(encoding="utf-8")
        assert "innerHTML" not in code and "eval(" not in code, js.name
        assert "localStorage.setItem('token" not in code and "sessionStorage" not in code, js.name


async def test_csp_allows_blob_previews_only_from_self(client):
    csp = (await client.get("/")).headers["content-security-policy"]
    assert "img-src 'self' data: blob:" in csp and "script-src 'self';" in csp and "frame-ancestors 'none'" in csp
