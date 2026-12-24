# Security

## Authentication and sessions

- Passwords are hashed with Argon2id (pwdlib). Unknown e-mails still run a hash check so timing does not reveal accounts.
- Access token: JWT (HS256), 15 minutes, kept in memory by the frontend only.
- Refresh token: HttpOnly cookie, `Secure` in production, `SameSite=Strict`, path `/api/auth`. Each refresh
  rotates it; presenting an old token revokes the whole session (reuse detection).
- Every request re-checks that the session, user and organization are active, so logout and deactivation
  take effect immediately. Password changes end all other sessions.
- Cookie endpoints reject foreign `Origin` headers (CSRF defence on top of SameSite).
- Rate limits: login (per IP+email, per IP, per email), registration, demo login, uploads, chat, search.
  The shared demo account also has a per-visitor and a daily chat limit to protect the Gemini quota.

## Authorization

All rules live in `backend/services/authorization.py` and are deny-by-default.

| Role | Can do |
|---|---|
| Employee | Read permitted documents, upload, chat, see departments |
| Department Admin | + see users of their department, manage every document in their department |
| Organization Admin | + manage users, roles, departments, all organization documents, read the audit log |
| Super Admin | + manage all organizations (documents stay organization-scoped) |
| Demo user | Read-only: no uploads or changes of any kind |

Document read access = same organization AND (visibility `organization` OR uploader OR department match for
`department` visibility OR explicit user/department grant OR department/organization admin in scope). This
condition is applied inside the SQL of listing, preview, download, search and chat retrieval. Objects in
other organizations, or that the user cannot read, return 404.

Conversations are visible only to their owner. Citations are re-checked against current permissions whenever
a conversation is opened; revoked or deleted documents are shown as "no longer available" without text.

## Uploads and storage

- Extension allow-list (PDF, DOCX, CSV, TXT, PNG, JPG/JPEG, WAV, MP3, M4A), file-signature check, DOCX must
  contain a Word document and no macros, zip-bomb limits, 25 MB limit enforced while reading.
- **There is no antivirus scan** (no ClamAV on the free tier). Files are never executed or served inline as
  HTML.
- Storage keys are random and never derived from the filename. The bucket is private; files are only served
  by the API after a permission check, with `Content-Disposition`, `nosniff` and a `sandbox` CSP.
- Production refuses uploads unless an S3 bucket is configured; the container disk is never used.

## LLM guardrails

- Only authorised chunks reach Gemini (permission-filtered retrieval). If nothing relevant is found the
  model is not called.
- Retrieved text is wrapped in `<source>` blocks and our delimiters inside documents are neutralised, so a
  document cannot close its block and pose as instructions. The system prompt tells the model to treat sources
  as untrusted, cite them, admit missing evidence and flag conflicts between versions.
- Questions matching common prompt-injection phrasings are refused and audited (`chat.blocked`).
- Answers: citation markers that do not match a provided source are removed; card numbers, Aadhaar, PAN, SSN,
  IBAN, API keys, private keys and passwords are masked. The same masking is applied before text is sent to
  Gemini for embeddings, reranking and answers.
- Sensitive-data detection flags documents at ingestion (heuristic, not a guarantee).

## Privacy notice (free tier)

The Gemini free tier may use inputs to improve Google's products. The UI and README warn users to upload
sample data only. Use a paid Gemini tier before handling real confidential documents.

## HTTP hardening

CSP (`default-src 'self'`, no inline scripts, `frame-ancestors 'none'`), HSTS in production,
`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Cache-Control: no-store` on
the API, no server header. CORS limited to configured origins.

## Audit events

`login.success`, `login.failed`, `login.demo`, `logout.all`, `user.registered`, `user.created`, `user.updated`,
`user.roles_changed`, `user.deactivated`, `user.password_changed`, `user.profile_updated`, `organization.created`,
`organization.updated`, `department.created`, `department.updated`, `department.deleted`, `document.upload`,
`document.download`, `document.delete`, `document.version_upload`, `document.reprocess`, `document.rename`,
`document.permissions_change`, `chat.blocked`. Details never contain
passwords, tokens or document text.

## Known gaps

No antivirus, no e-mail verification, no MFA, in-process rate limiting (one instance only), no backups on the
free database, heuristic injection and sensitive-data detection.
