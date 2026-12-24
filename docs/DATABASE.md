# Database

PostgreSQL 16 with the `vector` extension. The schema is created only by Alembic migrations
(`alembic upgrade head`, run automatically at container start).

| Migration | Contents |
|---|---|
| `c64ad3f4edd3` | Original users table |
| `7a1f2c9d0b11` | Organizations, departments, roles, permissions, user roles, sessions, audit logs, pgvector, seeded roles and demo account |
| `8b2d4e6f1a22` | Documents, versions, permissions, chunks (vector + full text), processing jobs, ingestion errors |
| `9c3e5f7a2b33` | Conversations and messages |

## Tables

| Table | Purpose | Key constraints and indexes |
|---|---|---|
| `organizations` | Tenants (`is_demo` marks the public demo) | unique `slug` |
| `departments` | Departments inside an organization | unique (organization, name) |
| `users` | Accounts; Argon2id password hashes | unique `email`; FK organization (cascade), department (set null) |
| `roles`, `permissions`, `role_permissions`, `user_roles` | RBAC catalogue and assignments | composite PKs |
| `session_records` | One row per login session; SHA-256 of the current refresh-token id | used for rotation and reuse detection |
| `audit_logs` | Security-relevant events (JSONB details, never secrets or document text) | indexes on organization, action, created_at |
| `documents` | One logical document: title, type, visibility, status, current version, metadata, sensitive flags | check: visibility in (organization, department, restricted); department visibility needs a department |
| `document_versions` | Every uploaded file version and its private storage key | unique (document, version) |
| `document_permissions` | Extra read grants to one user or one department | check: exactly one target; unique per target |
| `document_chunks` | Text chunks with page number, `content_tsv` (generated `to_tsvector('english', content)`), `embedding vector(768)` and the embedding model tag | GIN index on `content_tsv`; HNSW (`vector_cosine_ops`, m=16, ef_construction=64) on `embedding`; organization id denormalised for tenant filtering |
| `processing_jobs` | Durable job queue (status, attempts, run_after, locked_at) | index (status, run_after, created_at) for claiming |
| `ingestion_errors` | What failed, at which stage, and whether it was retryable | FK document (cascade) |
| `conversations` | Chat threads owned by one user in one organization | FK user and organization (cascade) |
| `messages` | User and assistant messages, status, citations (JSONB), retrieval metadata | check: role and status values |

Deleting a document cascades to its versions, grants, chunks, jobs and errors in the same transaction, so it
disappears from search and chat immediately; the stored files are removed afterwards.

## Embedding dimension

`vector(768)` is fixed by migration `8b2d4e6f1a22`. Chunks store `embedding_model`
(`gemini-embedding-001@768`), and search only compares vectors with the current tag, so models are never
mixed. Changing the dimension needs a new migration followed by re-indexing.

## Backups

Render's free Postgres has no backups and expires 30 days after creation. See `DEPLOYMENT.md` for a manual
`pg_dump` procedure; restore has not been tested on the free tier.
