"""Phase 4/5: embeddings storage, keyword + semantic retrieval, RRF, permission-filtered search."""
import uuid

from conftest import bearer, fake_vector, process_jobs, register, sql
from test_uploads import _admin, _dept, _member, upload

from backend.services.embeddings import model_tag
from backend.services.gemini import normalize
from backend.services.hybrid_search import Hit, reciprocal_rank_fusion


def _h(n: int) -> Hit:
    from datetime import datetime, timezone

    return Hit(chunk_id=uuid.UUID(int=n), document_id=uuid.uuid4(), document_title=f"d{n}", file_type="txt",
               version=1, document_updated_at=datetime.now(timezone.utc), chunk_index=0, page_number=None,
               content=f"chunk {n}")


def test_rrf_rewards_agreement():
    a, b, c = _h(1), _h(2), _h(3)
    fused = reciprocal_rank_fusion([a, b], [_h(2), c])
    assert fused[0].chunk_id == b.chunk_id  # in both lists
    assert fused[0].semantic_rank == 2 and fused[0].keyword_rank == 1
    assert {h.chunk_id for h in fused} == {a.chunk_id, b.chunk_id, c.chunk_id}


def test_normalize_and_model_tag():
    v = normalize([3.0, 4.0])
    assert abs(v[0] - 0.6) < 1e-9 and abs(v[1] - 0.8) < 1e-9
    assert model_tag() == "gemini-embedding-001@768"


async def _search(client, token, q):
    r = await client.get("/api/search", params={"q": q}, headers=bearer(token))
    assert r.status_code == 200, r.text
    return r.json()


async def test_hybrid_search_finds_relevant_chunk(client, fake_ai):
    token = await _admin(client)
    await upload(client, token, "leave.txt", b"Annual leave: employees receive 24 days of paid leave per year.")
    await upload(client, token, "it.txt", b"Laptops are replaced every three years by the IT team.")
    await process_jobs()
    res = await _search(client, token, "how many days of paid leave")
    assert res["semantic"] is True
    assert res["hits"][0]["document_title"] == "leave"
    assert any(c.get("task") == "RETRIEVAL_QUERY" for c in fake_ai.calls)


async def test_keyword_only_when_gemini_missing(client):
    from backend.services import gemini

    gemini.set_ai(None)
    token = await _admin(client)
    await upload(client, token, "fleet.txt", b"The company fleet uses electric vehicles.")
    await process_jobs()
    res = await _search(client, token, "electric vehicles")
    assert res["semantic"] is False and res["hits"][0]["document_title"] == "fleet"


async def test_search_never_returns_unreadable_chunks(client):
    admin = await _admin(client)
    hr = await _dept(client, admin, "HR")
    hr_emp, _ = await _member(client, admin, "hr@acme.com", department_id=hr)
    other, _ = await _member(client, admin, "other@acme.com")
    await upload(client, hr_emp, "salaries.txt", b"Confidential salary bands for HR staff.", visibility="department")
    await upload(client, admin, "public.txt", b"Salary is paid on the last working day.")
    globex = (await register(client, "g@globex.com", org="Globex"))["access_token"]
    await upload(client, globex, "globex.txt", b"Globex salary secrets.")
    await process_jobs()

    titles = {h["document_title"] for h in (await _search(client, other, "salary"))["hits"]}
    assert titles == {"public"}
    titles = {h["document_title"] for h in (await _search(client, hr_emp, "salary"))["hits"]}
    assert titles == {"public", "salaries"}
    titles = {h["document_title"] for h in (await _search(client, globex, "salary"))["hits"]}
    assert titles == {"globex"}


async def test_only_current_version_and_ready_documents_are_searched(client):
    token = await _admin(client)
    doc = await upload(client, token, "policy.txt", b"Old rule: remote work twice a week.")
    await process_jobs()
    await client.post(f"/api/documents/{doc['id']}/versions", headers=bearer(token),
                      files={"file": ("policy.txt", b"New rule: remote work three days a week.")})
    # Not processed yet: the document is queued, so nothing is served from it.
    assert (await _search(client, token, "remote work"))["hits"] == []
    await process_jobs()
    hits = (await _search(client, token, "remote work"))["hits"]
    assert len(hits) == 1 and "three days" in hits[0]["snippet"]


async def test_vectors_from_another_model_are_ignored(client):
    token = await _admin(client)
    await upload(client, token, "a.txt", b"Parking is free for employees.")
    await process_jobs()
    await sql("UPDATE document_chunks SET embedding_model = 'old-model@768'")
    res = await _search(client, token, "parking")
    assert res["semantic"] is False and res["hits"]  # still found by keyword


async def test_embeddings_are_stored_normalised(client):
    token = await _admin(client)
    await upload(client, token, "a.txt", b"Normalised vectors please.")
    await process_jobs()
    row = (await sql("SELECT vector_norm(embedding) AS n, vector_dims(embedding) AS d FROM document_chunks"))[0]
    assert abs(row["n"] - 1.0) < 1e-5 and row["d"] == 768


async def test_sensitive_values_are_masked_before_embedding(client, fake_ai):
    captured = []
    real = fake_ai.embed

    async def spy(texts, task_type):
        captured.extend(texts)
        return await real(texts, task_type)

    fake_ai.embed = spy
    token = await _admin(client)
    await upload(client, token, "card.txt", b"Corporate card 4111 1111 1111 1111 for travel.")
    await process_jobs()
    assert captured and all("4111" not in t for t in captured)
    # The stored chunk keeps the original (it is only visible to authorised readers).
    assert "4111" in (await sql("SELECT content FROM document_chunks"))[0]["content"]


def test_fake_vectors_are_similar_for_shared_words():
    a, b, c = fake_vector("paid leave days"), fake_vector("days of paid leave"), fake_vector("laptop refresh")
    dot = lambda x, y: sum(i * j for i, j in zip(x, y))  # noqa: E731
    assert dot(a, b) > dot(a, c)
