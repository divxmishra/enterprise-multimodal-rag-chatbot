# Project Progress Tracker

Status values: **Verified complete** · **Partial** · **Not started** · **Broken**
Evidence must be a real command or test result. See `docs/PROJECT_AUDIT.md` for the Phase 0 audit.

| Phase | Requirements (summary) | Status | Tests performed | Remaining work | Depends on | Evidence |
|---|---|---|---|---|---|---|
| 0. Audit | Map repo to roadmap | **Verified complete** (2026-12-23) | Stack built and run; endpoints called by hand | n/a | n/a | `docs/PROJECT_AUDIT.md` |
| 1. Setup and infrastructure | FastAPI, Postgres, Docker, Compose, env config, SQLAlchemy, Alembic, health checks, initial frontend | **Verified complete** (2026-12-23) | `tests/test_health.py` (4 tests): health, DB plus pgvector, security headers, pages | Redis in compose (added with Phase 3) | n/a | pgvector enabled by migration; migrations run on container start; `$PORT` binding; dev/prod requirements split |
| 2. Auth and RBAC | Register, login, hashing, JWT, refresh, logout, user mgmt, roles, permissions, RBAC, migrations, tests | **Verified complete locally** (2026-12-23) and **live on Render** (2026-12-24) | `pytest`: **41 passed** (auth 21, permissions 16, health 4), plus migrations down/up on every run; manual checks against dev DB | Browser walk-through of the login, sign-up and Explore pages (blocked: browser tool unresponsive); email verification (not in original Phase 2 scope); cleanup of expired session rows | Phase 1 | See "Phase 2 details" below |
| 3. Multimodal processing | PDF, DOCX, CSV, TXT, images (OCR), audio (STT), parsing, metadata, chunking | **Not started** | None | Everything; needs Redis + RQ and S3 storage | Phase 2 | Stubs only |
| 4. Embeddings and vector DB | MiniLM 384-d, pgvector, HNSW, metadata filtering, indexing | **Not started** (extension enabled) | None | Everything | Phase 3 | Stubs only |
| 5. Advanced RAG | Semantic + keyword search, RRF, CrossEncoder, Gemini Flash, citations, history | **Not started** | None | Everything; Gemini key from the user | Phase 4 | Stubs only |
| 6. Security and guardrails | Permission-aware retrieval, malware scan, sensitive data, prompt injection, audit log | **Partial**: audit log for auth and admin events exists | Audit tests in Phase 2 suite | Everything document-related | Phases 2 to 5 | `audit_logs` table |
| 7. Frontend and testing | Dashboards, chat UI, documents UI, admin UI, tests, RAG eval | **Partial**: login, sign-up, Explore, basic dashboard with users and departments | Pages and assets return 200; not tested in a browser | Chat, documents, full admin UI | Phases 2 to 6 | `frontend/` |
| 8. Render deployment | Web service, worker, Postgres, Key Value, storage, HTTPS, backups, monitoring | **Partial**: live at https://enterprise-rag-chatbot-uvol.onrender.com (2026-12-24). Web service and Postgres 16 + pgvector running on the free tier | Live checks 2026-12-24: health 200; database 200 with pgvector true; HSTS, CSP and X-Frame-Options present; demo 200 with HttpOnly+Secure+SameSite=Strict cookie; refresh rotation 200, 200; replaying an old refresh token gives 401 and revokes the session; foreign Origin 403; demo writes 403; no token 401; logout 204, then token 401; bad login 401; Super Admin login confirmed by owner | Storage (Phase 3); backups and worker not available on free tier | Phase 2 | `render.yaml` |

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
Deployed and verified live (2026-12-24). Super Admin login confirmed by owner. Owner: delete SUPERADMIN_PASSWORD from the Render env vars. Next: Phase 3 (document processing); needs the S3-compatible provider choice.
