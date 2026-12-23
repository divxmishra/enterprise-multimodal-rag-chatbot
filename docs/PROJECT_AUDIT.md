# Project Audit (Phase 0)

**Date:** 2026-12-23
**Commit audited:** `f30738b` (single commit on `main`, matches `origin/main`, clean working tree)
**Method:** read every non-stub source file, built and ran the Docker Compose stack locally, ran Alembic and pytest inside the API container, and called every implemented endpoint by hand.

## 1. Summary

The spec says an earlier milestone had 89 files covering most features. The 89 files exist, but **47 of them contain only a one-line placeholder** (`"""Reserved module: not yet implemented. See README.md."""`). Seven frontend JS files are empty (0 bytes).

| Phase | Verdict |
|---|---|
| 1. Setup and infrastructure | **Verified working** (minor gaps, see §3) |
| 2. Authentication and RBAC | **Partial**: register, login, JWT, and a 3-role check work. Most of the scope is missing. |
| 3. Multimodal processing | **Not started** (stubs only) |
| 4. Embeddings and vector DB | **Not started** (stubs only; pgvector extension not enabled) |
| 5. Advanced RAG | **Not started** (stubs only) |
| 6. Security and guardrails | **Not started** (stubs only) |
| 7. Frontend and testing | **Not started** beyond the Phase 1 health page |
| 8. Render deployment | **Not started** (no Render config; README and Caddyfile target EC2) |

## 2. What was verified (with evidence)

All checks were run on 2026-12-23 against the local Docker Compose stack.

| Check | Result |
|---|---|
| `docker compose up --build -d` | api and db containers start; db healthy |
| `alembic current` | `c64ad3f4edd3 (head)`: users table migration applied |
| `GET /api/health` | 200 `{"status":"healthy",...}` |
| `GET /api/health/database` | 200 `{"status":"connected"}` |
| `GET /` | 200, dashboard served |
| `pytest tests` (in container) | **1 passed** (`test_health_endpoint`), 1 cache-permission warning |
| `POST /api/auth/register` | 201; duplicate email gives 409 |
| `POST /api/auth/login` | 200 with access and refresh tokens; wrong password gives 401 |
| `GET /api/users/me` | 200 with access token; 401 with no token; 401 with a refresh token (type check works) |
| `GET /api/users/hr-test` as `user` role | 403 (role check works) |
| `POST /api/auth/refresh`, `POST /api/auth/logout` | **404** (do not exist) |
| 10 consecutive failed logins | all 401, **no rate limiting or lockout** |
| Security response headers | **none** (no HSTS, CSP, X-Frame-Options, X-Content-Type-Options) |
| `pg_extension` | only `plpgsql`: **`vector` extension not created** (image supports it) |

## 3. Module-by-module status

### Implemented and working
- `backend/main.py`: app, CORS, health endpoints, static frontend.
- `backend/config.py`: pydantic-settings, env-based.
- `backend/database.py`: async engine, session dependency.
- `backend/models/user.py`: `User` with `UserRole` enum `user | hr | admin`.
- `backend/schemas/auth.py`: register, login, user response, token response.
- `backend/utils/security.py`: Argon2 (pwdlib), JWT access and refresh creation, decode with type check.
- `backend/dependencies.py`: `get_current_user`, `require_roles(...)`.
- `backend/api/auth.py`: register, login.
- `backend/api/users.py`: `/me`, `/hr-test`.
- `migrations/`: Alembic configured (async), one migration (users).
- `docker/Dockerfile`, `docker-compose.yml`: python 3.11-slim, non-root user, pgvector/pg16 image.
- `frontend/index.html`, `css/style.css`, `js/app.js`: health check page and theme toggle.
- `tests/test_health.py`.

### Placeholder only (47 files)
- **api:** `admin.py`, `chat.py`, `documents.py`, `health.py`
- **models:** `audit.py`, `chat.py`, `chunk.py`, `document.py`, `permission.py`, `token.py`
- **schemas:** `chat.py`, `document.py`
- **services (all 19):** audio_processor, audit_service, authentication, authorization, chat_memory, chunker, classifier, document_parser, email_verification, embeddings, file_validation, guardrails, hybrid_search, image_processor, malware_scanner, rag_pipeline, reranker, sensitive_detector, vector_store
- **utils:** `hashing.py`, `logging.py`
- **workers:** `ingestion_tasks.py`, `worker.py`
- **scripts:** `benchmark.py`, `create_admin.py`
- **tests:** conftest, chunking, classification, embeddings, guardrails, permissions, rag, reranking, retrieval, uploads (`test_auth.py` is a comment only)
- **docker:** `Caddyfile` (EC2/HTTPS placeholder)

### Empty (0 bytes)
`frontend/js/admin.js`, `api.js`, `auth.js`, `chat.js`, `theme.js`, `uploads.js`

## 4. Gaps against the spec

### Phase 1
- `vector` extension is never created (needs `CREATE EXTENSION vector` in a migration).
- Migrations don't run automatically on startup; the README doesn't mention `alembic upgrade head`.
- The Dockerfile hardcodes port 8000 (Render needs `$PORT`), has no `HEALTHCHECK`, and copies no `tests/`.
- No Redis service in compose yet (needed from Phase 3).
- Env var names differ from spec §18.6: the code uses `ALLOWED_ORIGINS`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `MAX_UPLOAD_SIZE_MB`; the spec uses `CORS_ORIGINS`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `UPLOAD_MAX_SIZE_MB`.
- `pytest` and `pytest-asyncio` are in the production `requirements.txt` (should be dev-only).

### Phase 2
- **Role model mismatch:** the code has `user | hr | admin`; the spec requires Super Admin, Organization Admin, Department Admin, Employee.
- **Missing tables:** organizations, departments, roles, permissions, role_permissions, user_roles, session_records.
- Missing: refresh endpoint and token rotation, logout, session invalidation, user management APIs, org and department management, admin bootstrap (`create_admin.py` is a stub), centralized authorization service, auth tests.
- `is_verified` is stored but never set or enforced.
- Open self-registration with no organization: anyone can create an account.
- `users.py` has duplicate imports in the middle of the file (cosmetic).

### Phases 3 to 8
Not started. See the progress tracker.

## 5. Security findings (current code)

| # | Severity | Finding |
|---|---|---|
| S1 | High | No rate limiting or lockout on `/api/auth/login` (verified: 10 rapid failures all accepted). |
| S2 | High | Open registration with no tenant or approval: any visitor can create an account once deployed. |
| S3 | Medium | No refresh-token revocation: a stolen refresh token stays valid for 7 days, and logout is impossible. |
| S4 | Medium | No security headers (HSTS, CSP, X-Frame-Options, nosniff). |
| S5 | Low | Login timing differs for unknown emails (no dummy hash verify), which allows user enumeration. |
| S6 | Low | `debug` follows `DEBUG` env; make sure it is false in production (it is false by default). |
| OK | n/a | `.env` is git-ignored and was never committed; passwords hashed with Argon2; JWT `type` claim enforced. |

## 6. Test status
- 1 test exists and passes. Phase 2+ have no real tests.
- There is no test database or fixtures; the test imports the app with the real `.env` settings.

## 7. Render deployment blockers
1. No `render.yaml`, no production Dockerfile, no `$PORT` binding.
2. The README and Caddyfile describe EC2/Caddy; these must be replaced with Render docs.
3. **pgvector on Render Postgres** must be verified before provisioning (spec §18.2).
4. **Memory:** MiniLM embeddings, the CrossEncoder, Faster-Whisper and Tesseract will not fit Render's free 512 MB instances; the worker will need a paid instance. This needs a cost estimate and approval (spec §18.11).
5. **Document storage:** Render's filesystem is ephemeral. Choose a persistent disk (paid services only) or S3-compatible storage; this needs a decision and credentials.
6. **Malware scanning:** ClamAV needs about 1 GB+ RAM for signatures, so it also affects instance sizing.
