# Project Progress Tracker

Status values: **Verified complete** · **Partial** · **Not started** · **Broken**
Evidence must be a real command or test result. See `docs/PROJECT_AUDIT.md` for the Phase 0 audit.

| Phase | Requirements (summary) | Status | Tests performed | Remaining work | Depends on | Evidence |
|---|---|---|---|---|---|---|
| 0. Audit | Map repo to roadmap | **Verified complete** (2026-12-23) | Stack built and run; endpoints called by hand | n/a | n/a | `docs/PROJECT_AUDIT.md` |
| 1. Setup and infrastructure | FastAPI, Postgres, Docker, Compose, env config, SQLAlchemy, Alembic, health checks, initial frontend | **Verified complete** (2026-12-23) | `tests/test_health.py` (4 tests): health, DB plus pgvector, security headers, pages | Redis in compose (added with Phase 3) | n/a | pgvector enabled by migration; migrations run on container start; `$PORT` binding; dev/prod requirements split |
| 2. Auth and RBAC | Register, login, hashing, JWT, refresh, logout, user mgmt, roles, permissions, RBAC, migrations, tests | **Verified complete locally** (2026-12-23) and **live on Render** (2026-12-24) | `pytest`: **41 passed** (auth 21, permissions 16, health 4), plus migrations down/up on every run; manual checks against dev DB | Browser walk-through of the login, sign-up and Explore pages (blocked: browser tool unresponsive); email verification (not in original Phase 2 scope); cleanup of expired session rows | Phase 1 | See "Phase 2 details" below |
| 3. Multimodal processing | PDF, DOCX, CSV, TXT, images (OCR), audio (STT), parsing, metadata, chunking | **Complete locally, not verified live** | `test_uploads.py`, `test_chunking.py`: every format end to end with fake Gemini and local storage; validation, permissions, versions, deletion, retries, restart recovery | Live check with a real Backblaze bucket and Gemini key (owner adds keys) | Phase 2 | `backend/services/document_parser.py`, `backend/workers/` |
| 4. Embeddings and vector DB | Embeddings, pgvector, HNSW, metadata filtering, indexing | **Complete locally, not verified live** (Gemini 768-d instead of MiniLM 384-d, §25) | `test_retrieval.py`: normalised 768-d vectors, model tag filtering, re-indexing | Real Gemini embeddings | Phase 3 | migration `8b2d4e6f1a22` |
| 5. Advanced RAG | Semantic + keyword search, RRF, reranking, Gemini, citations, history | **Complete locally, not verified live** (Gemini rerank instead of CrossEncoder, §25) | `test_rag.py`, `test_guardrails.py` with fake Gemini | Answer quality with real Gemini; no RAG metrics measured | Phase 4 | `backend/services/rag_pipeline.py` |
| 6. Security and guardrails | Permission-aware retrieval, file checks, sensitive data, prompt injection, audit log | **Complete locally** (file-type checks only, no antivirus, §25) | Unauthorised text never in any prompt; injection blocked; masking; audit of document events | Heuristic detection only | Phases 2 to 5 | `docs/SECURITY.md` |
| 7. Frontend and testing | Dashboards, chat UI, documents UI, admin UI, tests, RAG eval | **Complete locally, not tested in a browser** | `test_frontend.py` (assets, CSP rules, element ids); full suite **141 passed** (2026-12-24, local Docker) | Browser walk-through; RAG evaluation with real Gemini | Phases 2 to 6 | `frontend/` |
| 8. Render deployment | Web service, worker, Postgres, Key Value, storage, HTTPS, backups, monitoring | **Partial**: live at https://enterprise-rag-chatbot-uvol.onrender.com (2026-12-24). Web service and Postgres 16 + pgvector running on the free tier | Live checks 2026-12-24: health 200; database 200 with pgvector true; HSTS, CSP and X-Frame-Options present; demo 200 with HttpOnly+Secure+SameSite=Strict cookie; refresh rotation 200, 200; replaying an old refresh token gives 401 and revokes the session; foreign Origin 403; demo writes 403; no token 401; logout 204, then token 401; bad login 401; Super Admin login confirmed by owner | Phases 3 to 7 deployed but storage and Gemini keys not set yet; backups not available on free tier | Phase 2 | `render.yaml` |

## Phase 2 details (2026-12-23)

**Data model** (migration `7a1f2c9d0b11`): organizations, departments, roles, permissions, role_permissions, user_roles, session_records, audit_logs. `users` gained organization, department, is_demo, last_login_at and updated_at; the old `role` enum was replaced. Existing dev users moved to "Default Organization" (USER/HR become employee, ADMIN becomes org_admin).

**Roles and permissions:**

| Role | Permissions |
|---|---|
| employee | departments:read, documents:read, documents:upload, chat:use |
| dept_admin | employee + users:read (own department), documents:manage |
| org_admin | dept_admin + organization:manage, users:manage, roles:assign, departments:manage, audit:read |
| super_admin | everything, across all organizations |

Demo (Explore) users are additionally denied every write permission.

**Covered by tests:**
- Registration: org creation, email normalisation, duplicates, validation, Argon2id hashing.
- Login: success and failure with identical errors, inactive user or organization refused.
- Access token required; a refresh token is rejected as an access token.
- Refresh rotation, plus reuse detection that revokes the whole session.
- Foreign Origin rejected on refresh; logout; logout-all; password change revokes other sessions.
- Demo: read-only, cannot log in with a password, can be disabled.
- Login rate limit gives 429; audit entries never contain passwords.
- RBAC: employees blocked from admin endpoints; cross-organization isolation (users, departments, audit logs, creating users in another org).
- org_admin cannot grant super_admin; role changes take effect immediately and are audited.
- The last org admin is protected; deactivation ends sessions; department-admin scope.
- Department rules: duplicate names, deletion unassigns users.
- Super admin: lists organizations and can deactivate one.

## Decisions (2026-12-23, from the user)
1. **Open sign-up** plus an **Explore** button for a read-only demo. Implemented.
2. **Hosting: free Render, with Gemini doing the AI work** (decided after Streamlit was ruled out). See `docs/DEPLOYMENT.md` and CLAUDE.md §25 for the resulting deviations (no local models, no separate worker, no backups, 30-day database).
3. **Document storage:** S3-compatible object storage.
4. **Malware scanning:** file-type and signature checks only (no ClamAV). The UI and docs must not call this a virus scan.
5. **Gemini key:** the user will provide it when Phase 5 needs it (via env or the Render dashboard, not chat).
6. Commits and pushes to `main` are approved.

## Next step
2026-12-24: Phases 3 to 7 coded, 141 tests passing locally, pushed. Owner: create the Backblaze bucket and a Gemini key and add them in Render (steps in `docs/DEPLOYMENT.md`). Then verify live: storage reachable, demo documents processed, upload of each format, cited answers.
