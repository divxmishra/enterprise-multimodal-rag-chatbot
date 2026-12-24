# API

Interactive documentation: `/docs` (Swagger) and `/redoc` on any running instance.

Authenticate with `Authorization: Bearer <access_token>`. Access tokens come from register, login, demo or
refresh; the refresh token is an HttpOnly cookie handled by the browser. Errors use `{"detail": ...}`.
Objects the caller may not see return **404**; permitted objects the caller may not change return **403**.

## Health

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` | Liveness |
| GET | `/api/health/database` | Database and pgvector status (503 if unreachable) |
| GET | `/api/health/services` | Whether storage and Gemini are configured (no secrets) |

## Authentication and profile

| Method | Path | Notes |
|---|---|---|
| POST | `/api/auth/register` | Creates a new organization; the user becomes its Org Admin. 201 |
| POST | `/api/auth/login` | `{email, password}`; rate limited |
| POST | `/api/auth/demo` | Read-only Explore account |
| POST | `/api/auth/refresh` | Rotates the refresh cookie, returns a new access token |
| POST | `/api/auth/logout` | Ends this session |
| POST | `/api/auth/logout-all` | Ends every session of the user |
| GET / PATCH | `/api/users/me` | Profile |
| POST | `/api/users/me/password` | Change password (ends other sessions) |

## Administration

| Method | Path | Permission |
|---|---|---|
| GET / POST | `/api/admin/users` | `users:read` / `users:manage` |
| GET / PATCH | `/api/admin/users/{id}` | `users:read` / `users:manage` (roles need `roles:assign`) |
| GET | `/api/admin/roles` | `users:read` |
| GET | `/api/admin/audit-logs` | `audit:read` |
| GET | `/api/admin/jobs?status=` | `documents:manage`; department admins see their department |
| GET / PATCH | `/api/organizations/me` | any user / `organization:manage` |
| GET | `/api/admin/organizations` | Super Admin |
| PATCH | `/api/admin/organizations/{id}` | Super Admin |
| GET / POST | `/api/departments` | `departments:read` / `departments:manage` |
| PATCH / DELETE | `/api/departments/{id}` | `departments:manage` |

## Documents

| Method | Path | Notes |
|---|---|---|
| POST | `/api/documents` | multipart: `file`, optional `title`, `visibility` (`organization`, `department`, `restricted`), `department_id`. 202, processed in the background. 409 duplicate, 413 too large, 415 bad type |
| GET | `/api/documents?q=&status=&limit=&offset=` | Only documents the caller can read |
| GET / PATCH | `/api/documents/{id}` | Details / rename (manager) |
| GET | `/api/documents/{id}/preview?limit=` | Extracted text chunks |
| GET | `/api/documents/{id}/download?version=&inline=` | File bytes (audited). Older versions: managers only |
| GET / POST | `/api/documents/{id}/versions` | List / upload a new version (manager) |
| POST | `/api/documents/{id}/reprocess` | Queue processing again (manager) |
| GET / PUT | `/api/documents/{id}/permissions` | `{visibility, department_id, user_ids, department_ids}` (manager) |
| GET | `/api/documents/{id}/errors` | Ingestion errors (manager) |
| DELETE | `/api/documents/{id}` | Removes the document, its index and its files (manager) |

A manager is the uploader, an Org Admin, or the Department Admin of the document's department (never a demo user).

## Search and chat

| Method | Path | Notes |
|---|---|---|
| GET | `/api/search?q=&limit=` | Hybrid search over readable documents; `semantic: false` means keyword-only |
| POST / GET | `/api/chat/conversations` | Create / list own conversations |
| GET / PATCH / DELETE | `/api/chat/conversations/{id}` | Messages with citations / rename / delete |
| POST | `/api/chat/conversations/{id}/messages` | `{content}` → `{conversation, user_message, assistant_message}` |
| POST | `/api/chat/conversations/{id}/messages/{message_id}/retry` | Retry a failed answer |

Assistant message `status`: `ok`, `no_evidence` (nothing relevant in readable documents; the LLM is not
called), `failed` (AI error; can be retried), `blocked` (guardrail).

A citation looks like:

```json
{"source_id": "S1", "document_id": "…", "document_title": "Leave policy", "file_type": "txt",
 "version": 2, "page_number": null, "chunk_index": 0, "snippet": "Full-time employees receive 24 days…"}
```

## Examples

```bash
URL=https://enterprise-rag-chatbot-uvol.onrender.com
TOKEN=$(curl -s -X POST $URL/api/auth/demo | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s "$URL/api/search?q=annual%20leave" -H "Authorization: Bearer $TOKEN"
CONV=$(curl -s -X POST $URL/api/chat/conversations -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['id'])")
curl -s -X POST $URL/api/chat/conversations/$CONV/messages -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"content":"How many days of annual leave do I get?"}'
curl -s -X POST $URL/api/documents -H "Authorization: Bearer $OWN_TOKEN" -F file=@policy.pdf -F visibility=organization
```
