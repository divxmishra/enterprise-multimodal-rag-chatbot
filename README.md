# Enterprise Multimodal RAG Chatbot

An enterprise knowledge platform: employees ask questions across company documents, images and recordings, and get answers grounded only in the sources they are allowed to see.

**Stack:** FastAPI, PostgreSQL 16 + pgvector, SQLAlchemy 2 (async), Alembic, Vanilla HTML/CSS/JS, Docker. Deployment target: Render.

## Current status

| Phase | Status |
|---|---|
| 1. Setup and infrastructure | Done |
| 2. Authentication and RBAC | Done (see below) |
| 3 to 8. Documents, embeddings, RAG, guardrails, full UI, Render deployment | Not started |

The detailed tracker is in [docs/PROJECT_PROGRESS.md](docs/PROJECT_PROGRESS.md), and the audit is in [docs/PROJECT_AUDIT.md](docs/PROJECT_AUDIT.md). Do not store confidential documents yet: document handling does not exist.

### What works today
- **Open sign-up:** creates a new organization with you as its Organization Admin.
- **Explore button:** a shared, read-only demo account, so anyone can look around without signing up.
- **Login:** Argon2id password hashing, short-lived JWT access tokens (15 min), and refresh tokens in an HttpOnly cookie.
- **Refresh-token rotation with reuse detection:** replaying an old refresh token ends the session.
- **Sessions:** logout, logout from all devices, and a password change signs out other sessions. Sessions are checked on every request, so logout and deactivation take effect immediately.
- **Four roles:** Super Admin, Organization Admin, Department Admin, Employee. Permissions are stored in the database and checked by one central service (`backend/services/authorization.py`); anything not granted is denied.
- **Isolation:** users of one organization cannot see another's data. Lookups across organizations return 404.
- **Management APIs:** users, departments, organizations, roles and audit logs.
- **Security:** rate limiting on login, sign-up and demo; security headers (CSP, X-Frame-Options, HSTS in production); an Origin check on cookie endpoints.
- **Migrations run automatically** when the container starts.

## Run locally (Windows, Docker Desktop)

1. `Copy-Item .env.example .env`
2. In `.env`, set the same strong password in `POSTGRES_PASSWORD` and inside `DATABASE_URL`, and set `JWT_SECRET_KEY`:
   `python -c "import secrets; print(secrets.token_urlsafe(48))"`
3. `docker compose up --build -d`
4. Open http://localhost:8000 (app) or http://localhost:8000/docs (API docs).

### Create the first Super Admin
The password is prompted for (or read from `SUPERADMIN_PASSWORD`); it is never passed on the command line:

```
docker compose exec api python -m scripts.create_admin --email you@company.com --name "Your Name"
```

### Run the tests
The tests use a separate `<db>_test` database. Every run migrates it down and then up again, so the migrations are tested too.

```
docker compose exec api pytest
```

### Useful commands
`docker compose ps` · `docker compose logs -f api` · `docker compose down`

## API overview (Phase 2)

| Method and path | Who |
|---|---|
| `POST /api/auth/register` · `/login` · `/demo` · `/refresh` · `/logout` · `/logout-all` | public / signed in |
| `GET, PATCH /api/users/me` · `POST /api/users/me/password` | signed in (not the demo account) |
| `GET, POST /api/admin/users` · `GET, PATCH /api/admin/users/{id}` | admins (scoped) |
| `GET /api/admin/roles` · `GET /api/admin/audit-logs` | admins |
| `GET, POST /api/departments` · `PATCH, DELETE /api/departments/{id}` | read: everyone · write: org admins |
| `GET, PATCH /api/organizations/me` | everyone / org admins |
| `GET /api/admin/organizations` · `PATCH /api/admin/organizations/{id}` | super admin |
| `GET /api/health` · `GET /api/health/database` | public |

## Known limitations
- The rate limiter keeps its counters in memory, which is fine for one web instance. With several instances it must move to Redis.
- Email verification is not implemented yet (`is_verified` is stored but not enforced).
- Old revoked and expired session rows are not cleaned up yet.
