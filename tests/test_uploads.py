"""Phase 3: upload validation, multimodal ingestion, document permissions, versions, deletion, jobs."""
from pathlib import Path

import pytest
from conftest import PASSWORD, bearer, process_jobs, register, sql
from samples import JPG, M4A, MP3, PNG, make_docx, make_pdf, make_wav, make_zip

STORAGE = Path("/tmp/rag-test-uploads")


async def _admin(client, email="admin@acme.com", org="Acme"):
    return (await register(client, email, org=org))["access_token"]


async def _member(client, admin_token, email, roles=None, department_id=None):
    body = {"name": "Member", "email": email, "password": PASSWORD, "designation": "Analyst"}
    if roles:
        body["roles"] = roles
    if department_id:
        body["department_id"] = department_id
    r = await client.post("/api/admin/users", headers=bearer(admin_token), json=body)
    assert r.status_code == 201, r.text
    r = await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    return r.json()["access_token"], r.json()["user"]["id"]


async def _dept(client, admin_token, name):
    r = await client.post("/api/departments", headers=bearer(admin_token), json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def upload(client, token, name, data, expect=202, **form):
    r = await client.post(
        "/api/documents", headers=bearer(token), files={"file": (name, data)},
        data={k: str(v) for k, v in form.items()},
    )
    assert r.status_code == expect, r.text
    return r.json()


async def _doc(client, token, doc_id):
    r = await client.get(f"/api/documents/{doc_id}", headers=bearer(token))
    return r


async def _preview_text(client, token, doc_id):
    r = await client.get(f"/api/documents/{doc_id}/preview", headers=bearer(token))
    assert r.status_code == 200, r.text
    return r.json()


# ---------- ingestion of every supported format ----------

async def test_txt_upload_is_processed_and_embedded(client, fake_ai):
    token = await _admin(client)
    doc = await upload(client, token, "leave.txt", b"Employees get 24 days of annual leave.\n\nApply in the HR portal.")
    assert doc["status"] == "queued" and doc["file_type"] == "txt"
    assert await process_jobs() == 1
    doc = (await _doc(client, token, doc["id"])).json()
    assert doc["status"] == "ready" and doc["chunk_count"] >= 1
    assert doc["embedding_model"] == "gemini-embedding-001@768" and doc["extraction_method"] == "text"
    rows = await sql("SELECT embedding IS NOT NULL AS has_vec, version FROM document_chunks WHERE document_id = $1",
                     __import__("uuid").UUID(doc["id"]))
    assert rows and all(r["has_vec"] and r["version"] == 1 for r in rows)
    assert any(c.get("task") == "RETRIEVAL_DOCUMENT" for c in fake_ai.calls)


async def test_pdf_text_layer_keeps_page_numbers(client):
    token = await _admin(client)
    doc = await upload(client, token, "handbook.pdf", make_pdf(["Travel policy covers economy flights only.",
                                                               "Expense claims are due within 30 days."]))
    await process_jobs()
    preview = await _preview_text(client, token, doc["id"])
    pages = {c["page_number"]: c["content"] for c in preview["chunks"]}
    assert "economy flights" in pages[1] and "30 days" in pages[2]
    d = (await _doc(client, token, doc["id"])).json()
    assert d["page_count"] == 2 and d["extraction_method"] == "text"


async def test_scanned_pdf_is_ocrd(client, fake_ai):
    token = await _admin(client)
    doc = await upload(client, token, "scan.pdf", make_pdf([""]))
    await process_jobs()
    d = (await _doc(client, token, doc["id"])).json()
    assert d["status"] == "ready" and d["extraction_method"] == "ocr"
    assert "4200 rupees" in (await _preview_text(client, token, doc["id"]))["chunks"][0]["content"]
    assert any(c.get("media") for c in fake_ai.calls)


async def test_docx_headings_and_tables(client):
    token = await _admin(client)
    data = make_docx("Benefits", ["Health insurance starts on day one."], [["Plan", "Cover"], ["Gold", "5 lakh"]])
    doc = await upload(client, token, "benefits.docx", data)
    await process_jobs()
    text = (await _preview_text(client, token, doc["id"]))["chunks"][0]["content"]
    assert "# Benefits" in text and "Gold | 5 lakh" in text and "day one" in text


async def test_csv_rows_carry_column_names(client):
    token = await _admin(client)
    doc = await upload(client, token, "offices.csv", b"city,headcount\nPune,120\nDelhi,80\n")
    await process_jobs()
    text = (await _preview_text(client, token, doc["id"]))["chunks"][0]["content"]
    assert "Row 1: city: Pune; headcount: 120" in text
    d = (await _doc(client, token, doc["id"])).json()
    assert d["metadata"]["row_count"] == 2 and d["metadata"]["columns"] == ["city", "headcount"]


@pytest.mark.parametrize("name,data,method,expected", [
    ("board.png", PNG, "ocr", "launch date is March 3"),
    ("board.jpg", JPG, "ocr", "launch date is March 3"),
    ("townhall.wav", make_wav(), "transcription", "remote work policy"),
    ("townhall.mp3", MP3, "transcription", "remote work policy"),
    ("townhall.m4a", M4A, "transcription", "remote work policy"),
])
async def test_images_and_audio_go_through_gemini(client, name, data, method, expected):
    token = await _admin(client)
    doc = await upload(client, token, name, data)
    await process_jobs()
    d = (await _doc(client, token, doc["id"])).json()
    assert d["status"] == "ready" and d["extraction_method"] == method
    assert expected in (await _preview_text(client, token, doc["id"]))["chunks"][0]["content"]


# ---------- validation ----------

@pytest.mark.parametrize("name,data,status", [
    ("virus.exe", b"MZ\x90\x00", 415),
    ("fake.pdf", b"MZ\x90\x00 this is not a pdf", 415),
    ("fake.png", b"GIF89a....", 415),
    ("empty.txt", b"", 415),
    ("binary.txt", b"abc\x00\x01\x02", 415),
    ("noext", b"hello", 415),
    ("archive.docx", make_zip({"evil.sh": b"rm -rf /"}), 415),
    ("macro.docx", make_zip({"[Content_Types].xml": b"x", "word/document.xml": b"x", "word/vbaProject.bin": b"x"}), 415),
])
async def test_rejected_files(client, name, data, status):
    token = await _admin(client)
    await upload(client, token, name, data, expect=status)
    assert (await sql("SELECT count(*) AS n FROM documents"))[0]["n"] == 0


async def test_size_limit(client, monkeypatch):
    from backend.config import settings

    monkeypatch.setattr(settings, "UPLOAD_MAX_SIZE_MB", 1)
    token = await _admin(client)
    await upload(client, token, "big.txt", b"a" * (1024 * 1024 + 1), expect=413)


async def test_path_traversal_filename_is_sanitised(client):
    token = await _admin(client)
    doc = await upload(client, token, "../../etc/passwd.txt", b"harmless text")
    assert doc["original_filename"] == "passwd.txt"
    key = (await sql("SELECT storage_key FROM document_versions"))[0]["storage_key"]
    assert ".." not in key and "passwd" not in key and key.startswith("orgs/")


async def test_duplicate_upload(client):
    token = await _admin(client)
    first = await upload(client, token, "a.txt", b"same content")
    dup = await upload(client, token, "b.txt", b"same content", expect=409)
    assert dup["detail"]["document_id"] == first["id"]


async def test_demo_user_cannot_upload(client):
    demo = (await client.post("/api/auth/demo")).json()["access_token"]
    await upload(client, demo, "x.txt", b"hello", expect=403)


# ---------- permissions ----------

async def test_cross_organization_isolation(client):
    acme = await _admin(client)
    doc = await upload(client, acme, "secret.txt", b"Acme merger plan")
    await process_jobs()
    other = await _admin(client, "boss@globex.com", "Globex")
    assert (await _doc(client, other, doc["id"])).status_code == 404
    assert (await client.get(f"/api/documents/{doc['id']}/download", headers=bearer(other))).status_code == 404
    assert (await client.get(f"/api/documents/{doc['id']}/preview", headers=bearer(other))).status_code == 404
    assert (await client.delete(f"/api/documents/{doc['id']}", headers=bearer(other))).status_code == 404
    assert (await client.get("/api/documents", headers=bearer(other))).json()["total"] == 0


async def test_department_and_restricted_visibility(client):
    admin = await _admin(client)
    hr, eng = await _dept(client, admin, "HR"), await _dept(client, admin, "Engineering")
    hr_emp, _ = await _member(client, admin, "hr@acme.com", department_id=hr)
    eng_emp, eng_id = await _member(client, admin, "eng@acme.com", department_id=eng)
    hr_lead, _ = await _member(client, admin, "hrlead@acme.com", roles=["dept_admin"], department_id=hr)

    dept_doc = await upload(client, hr_emp, "payroll.txt", b"Payroll runs on the 28th.", visibility="department")
    assert dept_doc["department_id"] == hr
    restricted = await upload(client, hr_emp, "review.txt", b"Private review notes.", visibility="restricted",
                              department_id=hr)
    public = await upload(client, hr_emp, "holidays.txt", b"Office closed on Diwali.")

    eng_ids = {d["id"] for d in (await client.get("/api/documents", headers=bearer(eng_emp))).json()["items"]}
    assert eng_ids == {public["id"]}
    assert (await _doc(client, eng_emp, dept_doc["id"])).status_code == 404
    # Department admin sees everything in their department, including restricted docs.
    lead_ids = {d["id"] for d in (await client.get("/api/documents", headers=bearer(hr_lead))).json()["items"]}
    assert lead_ids == {public["id"], dept_doc["id"], restricted["id"]}
    # Org admin sees all.
    assert (await client.get("/api/documents", headers=bearer(admin))).json()["total"] == 3

    # Employees cannot target another department.
    await upload(client, hr_emp, "x.txt", b"other dept", expect=403, visibility="department", department_id=eng)

    # Explicit grant to one user.
    r = await client.put(f"/api/documents/{restricted['id']}/permissions", headers=bearer(hr_emp),
                         json={"visibility": "restricted", "department_id": hr, "user_ids": [eng_id]})
    assert r.status_code == 200, r.text
    assert (await _doc(client, eng_emp, restricted["id"])).status_code == 200
    # ...but a grant does not let them manage it.
    assert (await client.delete(f"/api/documents/{restricted['id']}", headers=bearer(eng_emp))).status_code == 403


async def test_employee_cannot_manage_others_documents(client):
    admin = await _admin(client)
    emp, _ = await _member(client, admin, "emp@acme.com")
    doc = await upload(client, admin, "policy.txt", b"Org wide policy")
    for call in (
        client.delete(f"/api/documents/{doc['id']}", headers=bearer(emp)),
        client.post(f"/api/documents/{doc['id']}/reprocess", headers=bearer(emp)),
        client.get(f"/api/documents/{doc['id']}/permissions", headers=bearer(emp)),
        client.patch(f"/api/documents/{doc['id']}", headers=bearer(emp), json={"title": "x"}),
    ):
        assert (await call).status_code == 403
    assert (await client.get("/api/admin/jobs", headers=bearer(emp))).status_code == 403


async def test_permission_grant_must_stay_in_organization(client):
    admin = await _admin(client)
    doc = await upload(client, admin, "p.txt", b"text")
    other = await register(client, "x@globex.com", org="Globex")
    r = await client.put(f"/api/documents/{doc['id']}/permissions", headers=bearer(admin),
                         json={"visibility": "restricted", "user_ids": [other["user"]["id"]]})
    assert r.status_code == 400


# ---------- download, versions, deletion ----------

async def test_download_is_audited_and_safe(client):
    token = await _admin(client)
    doc = await upload(client, token, "notes.txt", b"plain notes")
    r = await client.get(f"/api/documents/{doc['id']}/download", headers=bearer(token))
    assert r.status_code == 200 and r.content == b"plain notes"
    assert r.headers["content-disposition"].startswith("attachment;")
    assert r.headers["x-content-type-options"] == "nosniff" and "sandbox" in r.headers["content-security-policy"]
    actions = [row["action"] for row in await sql("SELECT action FROM audit_logs")]
    assert "document.upload" in actions and "document.download" in actions
    assert (await client.get(f"/api/documents/{doc['id']}/download")).status_code == 401


async def test_new_version_replaces_index(client):
    token = await _admin(client)
    doc = await upload(client, token, "policy.txt", b"Old rule: 10 days leave.")
    await process_jobs()
    r = await client.post(f"/api/documents/{doc['id']}/versions", headers=bearer(token),
                          files={"file": ("policy.txt", b"New rule: 24 days leave.")})
    assert r.status_code == 202 and r.json()["current_version"] == 2
    await process_jobs()
    chunks = await sql("SELECT content, version FROM document_chunks")
    assert [c["version"] for c in chunks] == [2] and "24 days" in chunks[0]["content"]
    versions = (await client.get(f"/api/documents/{doc['id']}/versions", headers=bearer(token))).json()
    assert [v["version"] for v in versions] == [2, 1]
    old = await client.get(f"/api/documents/{doc['id']}/download?version=1", headers=bearer(token))
    assert old.content == b"Old rule: 10 days leave."


async def test_delete_removes_index_and_file(client):
    token = await _admin(client)
    doc = await upload(client, token, "gone.txt", b"to be deleted")
    await process_jobs()
    key = (await sql("SELECT storage_key FROM document_versions"))[0]["storage_key"]
    assert (STORAGE / key).exists()
    assert (await client.delete(f"/api/documents/{doc['id']}", headers=bearer(token))).status_code == 204
    assert (await sql("SELECT count(*) AS n FROM document_chunks"))[0]["n"] == 0
    assert not (STORAGE / key).exists()
    assert (await _doc(client, token, doc["id"])).status_code == 404


# ---------- job queue behaviour ----------

async def test_without_gemini_text_is_keyword_only_and_images_fail(client):
    from backend.services import gemini

    gemini.set_ai(None)
    token = await _admin(client)
    txt = await upload(client, token, "a.txt", b"keyword only text")
    img = await upload(client, token, "b.png", PNG)
    await process_jobs()
    t = (await _doc(client, token, txt["id"])).json()
    assert t["status"] == "ready" and t["embedding_model"] is None and "keyword" in t["status_message"]
    i = (await _doc(client, token, img["id"])).json()
    assert i["status"] == "failed" and "Gemini is not configured" in i["status_message"]
    errors = (await client.get(f"/api/documents/{img['id']}/errors", headers=bearer(token))).json()
    assert errors[0]["stage"] == "extract" and errors[0]["retryable"] is False


async def test_retryable_error_is_retried(client, fake_ai):
    from backend.services.gemini import AIError

    calls = {"n": 0}
    real = fake_ai.embed

    async def flaky(texts, task_type):
        calls["n"] += 1
        if calls["n"] == 1:
            raise AIError("Gemini error 429: quota", retryable=True)
        return await real(texts, task_type)

    fake_ai.embed = flaky
    token = await _admin(client)
    doc = await upload(client, token, "a.txt", b"retry me")
    await process_jobs()
    d = (await _doc(client, token, doc["id"])).json()
    assert d["status"] == "queued" and "Retrying" in d["status_message"]
    await sql("UPDATE processing_jobs SET run_after = now()")
    await process_jobs()
    assert (await _doc(client, token, doc["id"])).json()["status"] == "ready"
    jobs = (await client.get("/api/admin/jobs", headers=bearer(token))).json()
    assert jobs[0]["status"] == "done" and jobs[0]["attempts"] == 2


async def test_job_interrupted_by_restart_is_resumed(client):
    token = await _admin(client)
    doc = await upload(client, token, "a.txt", b"survives restarts")
    # Simulate an instance that claimed the job and was killed mid-way.
    await sql("UPDATE processing_jobs SET status = 'running', attempts = 1, locked_at = now() - interval '1 hour'")
    await process_jobs()
    assert (await _doc(client, token, doc["id"])).json()["status"] == "ready"


async def test_job_interrupted_too_often_fails(client):
    token = await _admin(client)
    doc = await upload(client, token, "a.txt", b"crashes the worker")
    await sql("UPDATE processing_jobs SET status = 'running', attempts = 3, locked_at = now() - interval '1 hour'")
    await process_jobs()
    d = (await _doc(client, token, doc["id"])).json()
    assert d["status"] == "failed" and "interrupted" in d["status_message"]


async def test_sensitive_data_is_flagged(client):
    token = await _admin(client)
    doc = await upload(client, token, "hr.txt", b"Card 4111 1111 1111 1111, PAN ABCDE1234F, mail a@b.com")
    await process_jobs()
    flags = (await _doc(client, token, doc["id"])).json()["sensitive_flags"]
    assert flags.get("credit_card") == 1 and flags.get("pan") == 1 and flags.get("email") == 1


async def test_services_health_reports_configuration(client):
    r = await client.get("/api/health/services")
    assert r.status_code == 200
    body = r.json()
    assert body["storage"]["backend"] == "local" and "bucket" not in str(body).lower()
