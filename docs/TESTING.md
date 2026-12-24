# Testing

```
docker compose exec api pytest          # whole suite
docker compose exec api pytest tests/test_rag.py -q
```

The suite runs against a separate `<db>_test` Postgres database (with pgvector), migrates it down to base and
up to head at the start of every run, and empties the tables between tests. Uploaded files go to a temporary
local folder. **Gemini is replaced by a deterministic offline fake** (`FakeAI` in `tests/conftest.py`):
hashed bag-of-words embeddings, canned OCR/transcription text, and reranking by word overlap. No network
access or API key is needed.

## What is covered

| File | Area |
|---|---|
| `test_health.py` | Health endpoints, security headers |
| `test_auth.py` | Register, login, demo, refresh rotation and reuse detection, logout, rate limits, password change |
| `test_permissions.py` | Roles, organization isolation, department scope, user and department management, audit scope |
| `test_chunking.py` | Chunk sizes, page boundaries, overlap, file signatures, filename sanitising, sensitive-data detection and masking |
| `test_uploads.py` | Every supported format end to end (upload → worker → chunks → vectors), rejected files (wrong signature, macros, non-Word ZIP, empty, binary text, size), path traversal, duplicates, demo upload denied, cross-organization 404s, department/restricted visibility, grants, managers vs readers, download headers and audit, versions replacing the index, deletion removing index and file, keyword-only mode without Gemini, retries, restart recovery, giving up after repeated interruptions |
| `test_retrieval.py` | RRF, normalised 768-d vectors, semantic + keyword search, permission-filtered search across departments and organizations, only current versions of ready documents, other-model vectors ignored, masking before embedding |
| `test_rag.py` | Grounded answer with citation, page numbers for PDFs, no-evidence path without an LLM call, **unauthorised text never present in any prompt**, conversation isolation, history, rename, delete, retry of failed answers, citations hidden after access is revoked, deleted documents no longer answered, blocked prompt injection (audited), injected delimiters neutralised, output masking and citation validation, input validation, missing Gemini key, demo rate limit |
| `test_guardrails.py` | Injection patterns (and normal questions that must pass), delimiter neutralising, citation helpers, rerank ordering, threshold and fallback |
| `test_frontend.py` | Demo seeding (idempotent) and a demo user getting a cited answer, re-indexing after Gemini is configured, every frontend asset served, no inline scripts/handlers/styles (CSP), every element id used by the JS exists, no unsafe HTML insertion or token storage, CSP content |

## What is not covered (be aware)

- **Real Gemini.** Answer quality, OCR accuracy and transcription accuracy are not measured; the fake only
  checks the plumbing. No RAG evaluation metrics are reported because none have been measured.
- **Real Backblaze B2.** The S3 code path runs only in production.
- **Browser end-to-end.** The frontend was not exercised in a real browser by automated tests; the checks
  above are static plus HTTP-level.
- **Load, memory and backup/restore** on Render.

## Last local run

See `docs/PROJECT_PROGRESS.md` for the date and result of the latest run.
