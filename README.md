# Enterprise Multimodal RAG Chatbot

An enterprise knowledge assistant. Employees upload documents, images and recordings, then ask questions
and get answers grounded **only** in sources they are allowed to read, with citations down to the page.

**Live:** https://enterprise-rag-chatbot-uvol.onrender.com (free tier: the first visit after 15 idle minutes
takes about a minute). Click **Explore the demo** to try it without an account.

> **Sample data only.** This deployment uses Google Gemini's free tier, which may use inputs to improve
> Google's products. Do not upload real confidential documents.

**Stack:** FastAPI, PostgreSQL 16 + pgvector, SQLAlchemy 2 (async), Alembic, Gemini API (embeddings, OCR,
transcription, reranking, answers), Backblaze B2 (S3 API), Vanilla HTML/CSS/JS, Docker, Render.

## Features

- **Accounts and organizations.** Open sign-up creates an organization with you as its admin; a shared
  read-only **Explore** account shows a demo organization with fictional policies.
- **Four roles** (Super Admin, Organization Admin, Department Admin, Employee) with database-stored
  permissions checked by one central service; anything not granted is denied.
- **Documents:** PDF (text layer, scanned pages OCR'd), DOCX (headings and tables), CSV, TXT, PNG/JPG (OCR),
  WAV/MP3/M4A (speech-to-text). Type and file-signature checks, 25 MB limit, private storage, versions,
  preview, download, reprocess, delete, duplicate detection, sensitive-data flags.
- **Access per document:** whole organization, one department, or restricted, plus explicit grants to people
  or departments.
- **Background processing** in a durable Postgres queue: retries with back-off, survives restarts, visible
  to admins.
- **Hybrid retrieval:** pgvector (HNSW, cosine) + Postgres full text, fused with Reciprocal Rank Fusion,
  reranked by Gemini. The permission filter is inside the SQL, so text you cannot read never reaches the AI.
- **Grounded chat:** citations with document, page and version; says so when the documents don't cover a
  question (without calling the AI); flags conflicting versions; conversation history, rename, delete, retry.
- **Guardrails:** prompt-injection checks on questions, neutralised delimiters in retrieved text, masking of
  card numbers, government ids and secrets, citation validation.
- **Admin:** users and roles, departments, processing jobs, audit log.
- **Security:** Argon2id, short-lived JWTs, rotating HttpOnly refresh cookie with reuse detection, rate
  limits, strict CSP and security headers, audit trail.

## Architecture

```mermaid
flowchart LR
    B[Browser] -->|HTTPS| W[FastAPI on Render<br/>API + frontend + worker]
    W --> P[(Postgres 16<br/>pgvector + full text)]
    W --> S[(Backblaze B2<br/>private bucket)]
    W --> G[Gemini API]
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Free-tier substitutions (Gemini instead of local
models, in-process worker instead of RQ, 768-dimension vectors) are listed there and in CLAUDE.md §25.

## Run locally (Docker Desktop)

1. `cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`).
2. In `.env`, set the same strong password in `POSTGRES_PASSWORD` and `DATABASE_URL`, and set
   `JWT_SECRET_KEY` (`python -c "import secrets; print(secrets.token_urlsafe(48))"`).
   Optional: `GEMINI_API_KEY` for OCR, transcription, semantic search and answers. Without `S3_BUCKET`,
   uploads are stored in a local folder (development only).
3. `docker compose up --build -d` (if port 8000 is taken: `API_PORT=8001 docker compose up -d`).
4. Open http://localhost:8000 (app) or http://localhost:8000/docs (API).

Create a Super Admin (the password is prompted for, never passed on the command line):

```
docker compose exec api python -m scripts.create_admin --email you@company.com --name "Your Name"
```

## Tests

```
docker compose exec api pytest
```

The suite uses a separate `<db>_test` database, migrates it down and up on every run, and replaces Gemini
with a deterministic offline fake, so it needs no API key. See [docs/TESTING.md](docs/TESTING.md) for what is
covered and what is not.

## Deploy

Render Blueprint (`render.yaml`): one free web service and one free Postgres. Storage and Gemini are added as
environment variables in the Render dashboard. Step by step: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## API examples

```bash
URL=https://enterprise-rag-chatbot-uvol.onrender.com
TOKEN=$(curl -s -X POST $URL/api/auth/demo | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s "$URL/api/search?q=annual%20leave" -H "Authorization: Bearer $TOKEN"
```

Full reference: [docs/API.md](docs/API.md) and `/docs` on the running service.

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Database](docs/DATABASE.md) ·
[Security](docs/SECURITY.md) · [Deployment](docs/DEPLOYMENT.md) · [Testing](docs/TESTING.md) ·
[Audit](docs/PROJECT_AUDIT.md) · [Progress](docs/PROJECT_PROGRESS.md)

## Known limitations

- **Free tier:** the database expires 30 days after creation and has no backups; the service sleeps when idle;
  one instance only (rate limits are in memory); Gemini free-tier quotas are small and may return "busy".
- **Not yet verified live:** Backblaze storage and the real Gemini API (the tests use stand-ins). Until both
  keys are set in Render, live uploads return 503 and chat says the AI service is not configured.
- **No antivirus scan.** Uploads get type and signature checks only.
- Files over 18 MB cannot be OCR'd or transcribed (Gemini inline limit); larger text PDFs/DOCX are fine.
- No streaming answers, e-mail verification or MFA. Prompt-injection and sensitive-data detection are
  heuristics, not guarantees.
- Backup and restore have not been tested.
