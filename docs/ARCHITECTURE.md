# Architecture

One FastAPI web service on Render's free tier, one Render PostgreSQL 16 database with pgvector, private
S3-compatible object storage (Backblaze B2), and the Gemini API. The frontend is static Vanilla JS served by
the same service, so there is a single origin and no CORS in normal use.

```mermaid
flowchart LR
    B[Browser<br/>Vanilla JS] -->|HTTPS, JWT + HttpOnly refresh cookie| W
    subgraph Render free web service 512 MB
      W[FastAPI app] --> Q[(In-process worker<br/>one job at a time)]
    end
    W -->|SQL, permission filters| P[(PostgreSQL 16<br/>pgvector + full text)]
    Q -->|claims jobs FOR UPDATE SKIP LOCKED| P
    W -->|private objects| S[(Backblaze B2<br/>S3 API)]
    Q --> S
    Q -->|OCR, transcription, embeddings| G[Gemini API]
    W -->|query embedding, rerank, answer| G
```

## Why it looks like this (free-tier constraints)

| Spec item | What runs instead | Why |
|---|---|---|
| all-MiniLM-L6-v2, CrossEncoder, Tesseract, Whisper | Gemini embeddings, Gemini rerank, Gemini OCR and transcription | Local models do not fit in 512 MB |
| 384-dimension vectors | 768 (`gemini-embedding-001`, normalised) | Dimension follows the model |
| Redis + RQ worker | Postgres job table + worker task inside the web process | Render has no free workers; jobs survive restarts |
| Persistent disk | Backblaze B2 bucket | Render free instances have no disk |

Approved in CLAUDE.md §25.

## Ingestion pipeline

1. `POST /api/documents`: extension allow-list, file signature check, DOCX zip/macro checks, size limit,
   SHA-256 duplicate check, store the bytes under a random key, insert `documents`, `document_versions` and a
   `processing_jobs` row in one transaction, wake the worker.
2. The worker claims the oldest due job (`FOR UPDATE SKIP LOCKED`). Jobs left `running` by a killed instance
   are reclaimed after 15 minutes; after 3 interrupted attempts the job fails.
3. Parse: PDF text layer (pypdf), with Gemini OCR for pages without text; DOCX (headings, tables); CSV
   (`column: value` rows); TXT; PNG/JPG OCR; WAV/MP3/M4A transcription.
4. Detect sensitive data (flags shown on the document), chunk page by page (1200 chars, 200 overlap).
5. Embed chunks with Gemini (high-risk values masked first).
6. Replace the document's chunks and mark it `ready`, in one transaction. Retryable errors (429/5xx) back off
   and retry; permanent errors mark the document `failed` and record an `ingestion_errors` row.

Without a Gemini key, text formats are indexed for keyword search only; images, audio and scanned PDFs fail
with a clear message. When a key is added, `scripts/seed_demo.py` (run at start-up) re-queues documents
without vectors.

## Question answering

```mermaid
sequenceDiagram
    participant U as User
    participant A as API
    participant P as Postgres
    participant G as Gemini
    U->>A: question
    A->>A: validate, block obvious prompt injection
    A->>G: embed query
    A->>P: vector search + full-text search, both filtered by the user's permissions
    A->>A: Reciprocal Rank Fusion (k=60)
    A->>G: rerank top 20 (scores 0-10, drop < 2)
    alt nothing relevant
        A-->>U: "documents you can access don't contain this" (no LLM call)
    else
        A->>G: answer from <sources> only, cite [S#]
        A->>A: drop unknown citations, mask high-risk values
        A-->>U: answer + citations (document, page, version)
    end
```

The permission condition (`readable_documents_condition`) is part of both SQL queries, so unauthorised text
is never loaded, reranked or sent to Gemini.

## Code map

| Path | Responsibility |
|---|---|
| `backend/api/` | HTTP endpoints (auth, users, admin, organizations, departments, documents, chat, search, health) |
| `backend/services/authorization.py` | Roles, permissions and every access rule (users and documents) |
| `backend/services/file_validation.py`, `document_parser.py`, `chunker.py`, `sensitive_detector.py` | Ingestion |
| `backend/services/gemini.py`, `embeddings.py` | Gemini REST client (no SDK) |
| `backend/services/hybrid_search.py`, `reranker.py`, `rag_pipeline.py`, `guardrails.py` | Retrieval and answers |
| `backend/services/storage.py` | S3-compatible storage; local folder only outside production |
| `backend/workers/` | Job queue processing and the in-process worker loop |
| `migrations/` | Alembic migrations (the only way the schema changes) |
| `frontend/` | `index.html` (app), `login.html`, `js/` modules, `css/` |
| `scripts/` | `create_admin.py` (Super Admin bootstrap), `seed_demo.py` (demo documents, re-index) |
