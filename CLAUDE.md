# CLAUDE.md
# ENTERPRISE MULTIMODAL RAG CHATBOT
## Master Engineering, Development, Integration, Testing & Render Deployment Specification

**Project:** Enterprise Multimodal RAG Chatbot with Intelligent Access Control  
**Backend:** Python + FastAPI  
**Frontend:** HTML5 + CSS3 + Vanilla JavaScript  
**Database:** PostgreSQL 16 + pgvector  
**AI:** LangChain + Gemini Flash  
**Vector Search:** pgvector + HNSW  
**Retrieval:** Hybrid Search + RRF + CrossEncoder Reranking  
**Background Processing:** Redis + RQ  
**Containerization:** Docker + Docker Compose  
**Deployment Platform:** Render  
**Deployment Target:** Complete production-deployed application

---

# 1. YOUR ROLE

Act as a complete senior engineering team:

- Senior AI Engineer
- RAG Architect
- Python Backend Engineer
- Frontend Engineer
- Database Engineer
- Security Engineer
- DevOps Engineer
- QA Engineer

Your responsibility is to inspect, build, integrate, test, secure and deploy the complete application.

Do not build a basic PDF chatbot.

Build a complete enterprise knowledge management platform with multimodal document understanding, intelligent retrieval, user authentication, RBAC, document-level permissions and grounded AI answers.

The final result must be publicly accessible through Render using HTTPS.

---

# 2. IMPORTANT EXISTING PROJECT HISTORY

This project has already undergone planning and implementation.

Do not treat it as a completely new project.

Previous development included:

- FastAPI backend.
- PostgreSQL configuration.
- Docker Compose.
- Environment configuration.
- SQLAlchemy models.
- Alembic migrations.
- User authentication.
- JWT implementation.
- RBAC.
- Document upload.
- Document processing.
- Chat functionality.
- Multimodal processing.
- Embeddings.
- Hybrid retrieval.
- Reranking.
- RAG pipeline.
- Guardrails.
- Audit logging.
- Background workers.
- Frontend.
- Automated tests.

An earlier implementation milestone included 89 files.

This is historical implementation information, not proof that every feature currently works.

Your first responsibility is to inspect the actual repository and establish its current state.

Preserve existing working code.

Do not unnecessarily rewrite existing modules.

Do not create duplicate implementations of already completed functionality.

---

# 3. NON-NEGOTIABLE REQUIREMENTS

1. No Streamlit.
2. No React, Next.js, Angular or Vue.
3. Frontend must use HTML5, CSS3 and Vanilla JavaScript.
4. PostgreSQL 16 + pgvector is the intended database architecture.
5. Use FastAPI for the backend.
6. Use Docker for deployment consistency.
7. Use Gemini API through environment configuration.
8. Use Redis and RQ for background processing where appropriate.
9. Enforce RBAC on the backend.
10. Enforce document permissions before retrieval context reaches the LLM.
11. Never hardcode production credentials.
12. Never fake API responses or test results.
13. Never mark unfinished features as complete.
14. Never expose confidential documents publicly.
15. Deployment must use Render, not AWS EC2.
16. Never provision billable infrastructure without the user's approval.
17. Continue working through development phases without repeatedly asking for permission.
18. Ask only when essential credentials, external authorization or irreversible decisions are required.

---

# 4. ORIGINAL EIGHT-PHASE DEVELOPMENT ROADMAP

This is the original project roadmap and must be preserved.

Do not discard it in favor of an unrelated development sequence.

## Phase 1: Project Setup and Infrastructure

Original scope:

- Repository structure.
- Python environment.
- FastAPI initialization.
- PostgreSQL configuration.
- Docker configuration.
- Docker Compose.
- Environment configuration.
- SQLAlchemy setup.
- Alembic initialization.
- Health-check endpoints.
- Initial frontend setup.

Historical status: Reported complete.

## Phase 2: Authentication and RBAC

Original scope:

- User registration.
- User login.
- Password hashing.
- JWT authentication.
- Refresh tokens.
- Logout.
- User management.
- Roles.
- Permissions.
- Role-based authorization.
- Database migrations.
- Authentication testing.

Historical status: Under development in the October 12 project discussion.

**Important: Phase 2 authentication and RBAC must be completed and tested before the first deployment milestone.**

## Phase 3: Multimodal Document Processing

Original scope:

- PDF processing.
- DOCX processing.
- CSV processing.
- Text extraction.
- Image processing.
- OCR.
- Audio processing.
- Speech-to-text.
- Document parsing.
- Metadata extraction.
- Document chunking.

## Phase 4: Embeddings and Vector Database

Original scope:

- Embedding generation.
- all-MiniLM-L6-v2.
- 384-dimensional embeddings.
- pgvector integration.
- PostgreSQL vector storage.
- HNSW indexing.
- Metadata filtering.
- Document indexing.

## Phase 5: Advanced RAG Pipeline

Original scope:

- Semantic search.
- Keyword search.
- Hybrid retrieval.
- Reciprocal Rank Fusion.
- CrossEncoder reranking.
- Gemini Flash integration.
- Context construction.
- Grounded answer generation.
- Citations.
- Conversation history.

## Phase 6: Security and Guardrails

Original scope:

- RBAC enforcement.
- Document-level permissions.
- Permission-aware retrieval.
- Malware detection.
- Sensitive-information detection.
- Prompt injection protection.
- Input/output validation.
- Audit logging.
- Secure document handling.

## Phase 7: Frontend and Testing

Original scope:

- Employee dashboard.
- Chat interface.
- Document management interface.
- Admin dashboard.
- Frontend/backend integration.
- Responsive UI.
- Unit testing.
- Integration testing.
- Security testing.
- RAG evaluation.
- Bug fixing.

## Phase 8: Production Deployment

Originally planned as an incremental deployment process.

The deployment platform is now officially **Render**.

Original deployment objectives remain:

- Production environment.
- Database connectivity.
- Background workers.
- HTTPS.
- Environment configuration.
- Persistent document storage.
- Health monitoring.
- Backups.
- Live testing.

The detailed Render deployment process is defined in Section 18.

---

# 5. IMPLEMENTATION STRATEGY

Follow the original eight phases, but first audit the repository.

Create a mapping between:

- Previously completed functionality.
- Partially implemented functionality.
- Missing functionality.
- Broken functionality.
- Untested functionality.

Do not restart Phase 1 if its implementation is already working.

If a phase is already implemented, verify it and mark it as verified complete.

If it is partially implemented, finish it.

If it is broken, repair it.

If it is missing, implement it.

Maintain a phase tracker in:

`docs/PROJECT_PROGRESS.md`

Include:

- Phase number.
- Original requirements.
- Current implementation status.
- Tests performed.
- Remaining work.
- Dependencies.
- Completion evidence.

---

# 6. PRODUCT FUNCTIONALITY

The platform must support three primary user experiences.

## Employee

- Secure login.
- Upload authorized documents.
- Ask questions.
- Search internal knowledge.
- Receive grounded answers.
- View citations.
- Preview authorized documents.
- Download permitted documents.
- Continue previous conversations.

## Administrator

- Manage users.
- Manage departments.
- Assign roles.
- Manage document permissions.
- Upload and manage documents.
- Monitor processing jobs.
- View audit logs.
- Monitor system health.

## AI Processing System

- Process multimodal documents.
- Extract text and structured information.
- Generate embeddings.
- Perform hybrid retrieval.
- Rerank results.
- Enforce access permissions.
- Generate grounded answers.
- Return citations.

---

# 7. TECHNOLOGY STACK

## Backend

- Python.
- FastAPI.
- Pydantic.
- SQLAlchemy 2.x.
- Alembic.
- REST APIs.
- Argon2id.
- JWT.

## Database

- PostgreSQL 16.
- pgvector.
- HNSW.
- PostgreSQL Full-Text Search.

## AI and RAG

- LangChain.
- Gemini Flash API.
- all-MiniLM-L6-v2.
- CrossEncoder MiniLM.
- Hybrid retrieval.
- Reciprocal Rank Fusion.
- RAG evaluation.

## Multimodal processing

- Docling.
- PyMuPDF.
- python-docx.
- Pandas.
- Tesseract OCR.
- Faster-Whisper.

Use only the dependencies actually needed by the implementation.

## Background processing

- Redis.
- RQ workers.

## Frontend

- HTML5.
- CSS3.
- Vanilla JavaScript.

## Infrastructure

- Docker.
- Docker Compose.
- Render Web Services.
- Render Background Workers.
- Render PostgreSQL.
- Render Key Value where needed.
- Render persistent storage where supported and appropriate.

---

# 8. SYSTEM ARCHITECTURE

```text
                EMPLOYEES / ADMIN
                        |
                        v
                 FRONTEND
              HTML / CSS / JS
                        |
                        v
                 RENDER HTTPS
                        |
                        v
                  FASTAPI
                        |
           +------------+------------+
           |            |            |
           v            v            v
       AUTH/RBAC     DOCUMENTS      CHAT
           |            |            |
           +------------+------------+
                        |
                        v
                PERMISSION ENGINE
                        |
           +------------+------------+
           |                         |
           v                         v
      POSTGRESQL                  REDIS
      + PGVECTOR                    |
           |                        v
           |                    RQ WORKERS
           |                        |
           |                 DOCUMENT INGESTION
           |                        |
           |                 OCR / TRANSCRIPTION
           |                        |
           |                 CHUNKING / EMBEDDINGS
           |                        |
           +------------------------+
                        |
                        v
                 HYBRID RETRIEVAL
                        |
              +---------+---------+
              |                   |
              v                   v
          VECTOR SEARCH       KEYWORD SEARCH
              |                   |
              +---------+---------+
                        |
                        v
                       RRF
                        |
                        v
                   RERANKING
                        |
                        v
               SECURITY VALIDATION
                        |
                        v
                   GEMINI FLASH
                        |
                        v
                ANSWER + CITATIONS
                        |
                        v
                    FRONTEND
```

---

# 9. AUTHENTICATION AND RBAC

Implement:

- Registration.
- Login.
- Logout.
- JWT access tokens.
- Refresh token rotation.
- Password hashing.
- Session invalidation.
- Account management.
- Organization management.
- Department management.

Roles:

1. Super Admin.
2. Organization Admin.
3. Department Admin.
4. Employee.

Implement centralized authorization services.

Support:

- Organization-level access.
- Department-level access.
- Role-level access.
- Individual document permissions.

Use deny-by-default authorization.

### Critical security rule

Unauthorized document content must never enter the LLM context.

Apply permission filters within database retrieval queries wherever possible.

Test:

- Cross-organization isolation.
- Unauthorized document access.
- Unauthorized downloads.
- Unauthorized citations.
- Direct API access.
- Search endpoint authorization.
- Conversation ownership.

Frontend hiding is not security.

---

# 10. MULTIMODAL DOCUMENT MANAGEMENT

Support:

| Format | Processing |
|---|---|
| PDF | Parsing and OCR |
| DOCX | Structured extraction |
| CSV | Structured data |
| TXT | Text extraction |
| PNG | OCR |
| JPG/JPEG | OCR |
| WAV | Speech-to-text |
| MP3 | Speech-to-text |
| M4A | Speech-to-text |

Implement:

- Secure upload.
- MIME and file signature validation.
- File size limits.
- Malware scanning.
- Private storage.
- Metadata extraction.
- Processing status.
- Background jobs.
- Chunking.
- Embedding generation.
- Document deletion.
- Reprocessing.
- Version management.

Default upload limit: 25 MB, configurable.

Do not claim a format works until its processing pipeline is tested.

---

# 11. EMBEDDINGS AND VECTOR STORAGE

Use all-MiniLM-L6-v2 initially.

Expected dimensions: 384.

Implement:

- Batch embedding generation.
- Model version tracking.
- Metadata preservation.
- pgvector storage.
- HNSW indexing.
- Duplicate detection.
- Retry handling.
- Re-indexing.

Do not mix incompatible embedding models or dimensions.

---

# 12. ADVANCED RAG

Implement:

1. Query processing.
2. Query embeddings.
3. Semantic retrieval.
4. Keyword retrieval.
5. Permission-filtered search.
6. Reciprocal Rank Fusion.
7. CrossEncoder reranking.
8. Context construction.
9. Gemini Flash generation.
10. Citation generation.
11. Conversation history.

The LLM must answer from authorized evidence.

When evidence is insufficient, it must explicitly communicate that.

Handle conflicting document versions and outdated information.

Treat retrieved documents as untrusted input.

Protect against indirect prompt injection.

Citations must identify actual documents and page numbers where available.

---

# 13. CHAT AND CONVERSATION MANAGEMENT

Implement:

- New conversation.
- Conversation history.
- Rename conversation.
- Delete conversation.
- Message timestamps.
- Retry failed responses.
- Source citations.
- Document previews.
- Streaming where reliable.
- Loading indicators.
- Error handling.

Conversations must be isolated by user and organization.

---

# 14. SECURITY AND AUDIT LOGGING

Implement:

- Password hashing.
- Secure JWT handling.
- CSRF protection where applicable.
- Rate limiting.
- CORS restrictions.
- Secure HTTP headers.
- Input validation.
- SQL injection protection.
- File validation.
- Malware scanning.
- Prompt injection defenses.
- Sensitive-data detection.
- Audit logging.
- Secure storage.

Audit important events:

- Login.
- Failed login.
- User creation.
- Role changes.
- Document upload.
- Document download.
- Document deletion.
- Permission changes.
- Administrative actions.

Never log passwords, secrets, access tokens or unnecessary confidential document content.

---

# 15. DATABASE DESIGN

Use PostgreSQL 16 with pgvector.

Required entities:

- organizations
- departments
- users
- roles
- permissions
- role_permissions
- user_roles
- documents
- document_permissions
- document_versions
- document_chunks
- conversations
- messages
- audit_logs
- session_records
- ingestion_errors

Use:

- Foreign keys.
- Constraints.
- Appropriate indexes.
- Timestamps.
- Transaction management.
- Organization isolation.
- Alembic migrations.

The production database must not depend on an ephemeral container filesystem.

---

# 16. FRONTEND

Build a responsive professional enterprise interface.

Main sections:

1. Login and registration.
2. Employee dashboard.
3. AI chat.
4. Document management.
5. Admin dashboard.
6. User management.
7. Department management.
8. Permissions.
9. Audit logs.

Design requirements:

- Clean SaaS interface.
- Minimal visual clutter.
- Clear navigation.
- Responsive mobile and desktop layouts.
- Proper loading states.
- Empty states.
- Error states.
- Confirmation for destructive actions.
- Accessible components.

Every visible action must work.

Use modular Vanilla JavaScript.

---

# 17. TESTING

Use pytest.

Implement:

- Unit tests.
- Integration tests.
- Security tests.
- End-to-end tests.
- RAG evaluation.

Test authentication, RBAC, document uploads, OCR, transcription, embeddings, hybrid search, reranking, citations, background workers and frontend integration.

Critical acceptance requirements:

1. Users can authenticate.
2. Administrators can manage roles.
3. Employees can upload authorized documents.
4. Documents are processed successfully.
5. Embeddings are stored.
6. Questions return grounded answers.
7. Citations are correct.
8. Unauthorized content never reaches the LLM.
9. Conversation history works.
10. Document deletion invalidates indexed content.
11. Background workers function.
12. The system survives service restarts.
13. Database backups can be restored.
14. Production HTTPS works.
15. Cross-tenant security tests pass.

Do not invent test results or RAG evaluation metrics.

---

# 18. RENDER PRODUCTION DEPLOYMENT

**Render is the exclusive deployment target for this project.**

Do not deploy to AWS EC2.

Do not create AWS EC2 deployment instructions as the primary deployment workflow.

Build a Render-compatible production architecture.

## 18.1 Render service architecture

Use the appropriate Render services:

| Service | Responsibility |
|---|---|
| Render Web Service | FastAPI application and API |
| Render PostgreSQL | Persistent relational and vector database |
| Render Background Worker | RQ background jobs |
| Render Key Value | Redis-compatible queue and caching where appropriate |
| Render Persistent Disk or private object storage | Persistent uploaded documents |

Evaluate the current Render service capabilities and plan limitations before implementation.

Do not assume that Render's filesystem is persistent.

Do not store uploaded production documents in an ephemeral filesystem.

If using Render Persistent Disks, verify the plan requirements, supported service type and mounting behavior.

For scalable document storage, prefer private S3-compatible object storage with restricted access.

## 18.2 PostgreSQL deployment

Use Render PostgreSQL.

Requirements:

- PostgreSQL 16 compatibility.
- pgvector extension availability.
- Persistent database.
- Private database connectivity where supported.
- Secure credentials.
- Database migrations.
- Connection pooling.
- Backups.
- Restore testing.

Before choosing the production database, verify that pgvector is supported by the selected Render PostgreSQL environment.

If the extension is unavailable, investigate a compatible PostgreSQL hosting option before changing the database architecture.

Do not silently replace pgvector with an unrelated vector database.

## 18.3 Backend deployment

Deploy FastAPI as a Render Web Service.

Requirements:

- Production Dockerfile.
- Correct build command.
- Correct start command.
- Port binding through Render's PORT environment variable.
- Health endpoint.
- Environment variables.
- Database connection.
- Logging.
- Secure configuration.

The application must bind to:

`0.0.0.0:$PORT`

Use an appropriate production ASGI server configuration.

Do not use development reload mode in production.

## 18.4 Background workers

Deploy RQ workers separately from the web service.

Requirements:

- Same compatible application image.
- Shared configuration.
- Redis connection.
- Reliable job execution.
- Retry policies.
- Failure tracking.
- Graceful shutdown.

Do not run long OCR, transcription or embedding jobs directly inside normal API requests.

## 18.5 Frontend deployment

Preferred approach:

Serve the Vanilla JavaScript frontend through the FastAPI application when practical.

Alternatively, deploy it as a separate Render Static Site.

Choose the simplest architecture that maintains secure API communication.

Configure CORS correctly if frontend and backend use different domains.

## 18.6 Render environment variables

Configure production variables through Render's environment configuration.

Required variables include:

```env
APP_ENV=production
APP_SECRET_KEY=

DATABASE_URL=
REDIS_URL=

JWT_SECRET_KEY=
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

GEMINI_API_KEY=
GEMINI_MODEL=

EMBEDDING_MODEL=all-MiniLM-L6-v2
EMBEDDING_DIMENSION=384
RERANKER_MODEL=

UPLOAD_MAX_SIZE_MB=25

DOCUMENT_STORAGE_BACKEND=
DOCUMENT_STORAGE_PATH=

AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_REGION=
AWS_S3_BUCKET=

FRONTEND_URL=
CORS_ORIGINS=

LOG_LEVEL=INFO
```

Only configure AWS credentials if private S3-compatible storage is actually selected.

Never put secrets in GitHub.

Never expose secrets in frontend JavaScript.

## 18.7 Docker deployment

Maintain separate configurations for:

- Local development.
- Production.

Use Docker Compose for local integration testing.

Use production-compatible Docker images on Render.

Ensure:

- Non-root execution where practical.
- Health checks.
- Correct startup ordering.
- Graceful shutdown.
- Persistent data configuration.
- Minimal production images.
- No unnecessary development dependencies.

## 18.8 Domain and HTTPS

Use Render-provided HTTPS.

If the user owns a domain, provide instructions for connecting it.

Verify:

- HTTPS certificate.
- HTTP-to-HTTPS behavior.
- API availability.
- Frontend availability.
- CORS.
- Cookie security.
- Authentication.

Do not claim a custom domain is configured until verified.

## 18.9 Backups

Implement:

- PostgreSQL backup strategy.
- Document backup strategy.
- Retention policy.
- Recovery documentation.
- Restore testing.

Use available Render backup capabilities according to the selected plan.

For uploaded files, maintain independent backups if using external object storage.

Do not rely on the application container's filesystem as the only backup.

## 18.10 Monitoring

Implement:

- Health endpoints.
- Application logs.
- Worker logs.
- Database health checks.
- Failed job monitoring.
- Processing status.
- Storage monitoring.
- Error reporting.

Verify actual production behavior after deployment.

## 18.11 Render cost control

Before deployment:

- Check current Render pricing.
- Identify services that incur charges.
- Estimate monthly costs.
- Check free-tier restrictions and sleep behavior.
- Identify storage and database limitations.
- Present the expected cost to the user.
- Obtain approval before provisioning billable services.

Do not promise permanent free production hosting.

Do not introduce paid infrastructure without approval.

---

# 19. PRODUCTION DEPLOYMENT SEQUENCE

Follow this order:

1. Complete Phase 1.
2. Complete and test Phase 2 authentication/RBAC.
3. Verify database migrations.
4. Prepare production Docker configuration.
5. Create Render deployment configuration.
6. Present estimated hosting costs.
7. Obtain approval for billable resources.
8. Create/configure Render PostgreSQL.
9. Verify pgvector availability.
10. Configure Redis-compatible service.
11. Deploy FastAPI.
12. Deploy background worker.
13. Deploy or serve frontend.
14. Configure private document storage.
15. Configure production secrets.
16. Run migrations.
17. Run health checks.
18. Verify login and RBAC.
19. Verify HTTPS.
20. Perform initial live acceptance testing.

This is the first deployment milestone.

Afterward, continue Phases 3 through 7 and update the production application incrementally.

Perform the final complete acceptance tests after all features are integrated.

Do not leave the final application partially deployed.

---

# 20. PROJECT STRUCTURE

Adapt the existing repository.

Suggested organization:

```text
enterprise-rag-chatbot/
│
├── backend/
│   ├── app/
│   │   ├── core/
│   │   ├── api/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── auth/
│   │   ├── rbac/
│   │   ├── documents/
│   │   ├── ingestion/
│   │   ├── embeddings/
│   │   ├── retrieval/
│   │   ├── reranking/
│   │   ├── rag/
│   │   ├── chat/
│   │   ├── guardrails/
│   │   ├── audit/
│   │   └── workers/
│   │
│   ├── migrations/
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/
│   ├── index.html
│   ├── login.html
│   ├── dashboard.html
│   ├── chat.html
│   ├── documents.html
│   ├── admin.html
│   ├── css/
│   ├── js/
│   └── assets/
│
├── infrastructure/
│   ├── docker/
│   ├── render/
│   ├── scripts/
│   └── backups/
│
├── docs/
│   ├── PROJECT_AUDIT.md
│   ├── PROJECT_PROGRESS.md
│   ├── ARCHITECTURE.md
│   ├── API.md
│   ├── DATABASE.md
│   ├── SECURITY.md
│   ├── DEPLOYMENT.md
│   └── TESTING.md
│
├── docker-compose.yml
├── docker-compose.prod.yml
├── render.yaml
├── .env.example
├── .gitignore
├── README.md
└── CLAUDE.md
```

The exact structure must follow the existing implementation where possible.

---

# 21. REQUIRED DOCUMENTATION

Maintain:

- README.md
- ARCHITECTURE.md
- API.md
- DATABASE.md
- SECURITY.md
- DEPLOYMENT.md
- TESTING.md
- PROJECT_AUDIT.md
- PROJECT_PROGRESS.md

DEPLOYMENT.md must explain Render setup, database configuration, workers, storage, environment variables, deployment, HTTPS, backups and troubleshooting.

---

# 22. FINAL DEFINITION OF DONE

The project is complete only when:

- All eight original phases are implemented or verified.
- All critical features are integrated.
- Authentication works.
- RBAC works.
- Document-level permissions work.
- Multimodal ingestion works.
- Embeddings work.
- Hybrid retrieval works.
- Reranking works.
- Gemini integration works.
- Citations are verified.
- Chat history works.
- Guardrails are tested.
- Audit logging works.
- Docker configurations work.
- Render deployment is successful.
- Production PostgreSQL and pgvector work.
- Background workers work.
- Documents persist securely.
- HTTPS works.
- Backups and restoration are tested.
- Critical acceptance tests pass.
- Documentation reflects actual behavior.

A deployed URL alone does not mean the project is complete.

The complete application must work through that URL.

---

# 23. HOW TO WORK

Act as an autonomous engineering agent.

- Audit before changing.
- Preserve existing functionality.
- Follow the original eight phases.
- Avoid unnecessary rewrites.
- Implement real integrations.
- Test every significant change.
- Fix errors before moving forward.
- Update documentation.
- Keep Git clean.
- Never commit secrets.
- Never expose credentials.
- Never create billable Render resources without approval.
- Never claim unverified success.
- Continue automatically whenever no external authorization is needed.

At every phase completion, report:

**Completed:** Actual functionality implemented.

**Tests:** Actual test results.

**Remaining:** Missing work and blockers.

**Next phase:** Next implementation steps.

---

# 24. FIRST ACTION

Begin with Phase 0: Repository Audit.

Inspect the existing repository in detail.

Create:

`docs/PROJECT_AUDIT.md`

And:

`docs/PROJECT_PROGRESS.md`

Map the current codebase against the original eight-phase roadmap.

Identify:

- Completed modules.
- Incomplete modules.
- Broken integrations.
- Missing functionality.
- Security vulnerabilities.
- Test failures.
- Render deployment blockers.

Then start with the earliest incomplete dependency.

Do not rebuild everything from scratch.

Do not stop after producing a plan.

Continue implementation through all eight phases.

**FINAL OBJECTIVE: A COMPLETE, SECURE, TESTED, MULTIMODAL ENTERPRISE RAG CHATBOT, DEPLOYED AND OPERATIONAL ON RENDER.**

# END OF MASTER SPECIFICATION

---

# 25. APPROVED DEVIATIONS (decided by the project owner, 2026-12-23)

These override the sections above. Details: `docs/DEPLOYMENT.md`, `docs/PROJECT_PROGRESS.md`.

1. **Hosting: Render free tier only** (no paid services). Web service 512 MB, sleeps when idle; free Postgres expires after 30 days.
2. **Gemini replaces local models**: embeddings, OCR, speech-to-text and (if needed) reranking go through the Gemini API, because all-MiniLM-L6-v2, CrossEncoder, Tesseract and Faster-Whisper do not fit in 512 MB. Embedding dimension follows the chosen Gemini model, not 384.
3. **No separate RQ worker**: Render has no free background workers. Background jobs run inside the web service, queued durably in Postgres.
4. **Open sign-up** creates a new organization (the user becomes Org Admin), plus a public read-only **Explore** demo account.
5. **Document storage: S3-compatible object storage.**
6. **Malware scanning: file-type and signature checks only** (no ClamAV). Never present it as a virus scan.
7. **Gemini free tier may use inputs to improve Google products**: the UI and docs must warn against uploading real confidential data.
8. Commits and pushes to `main` are pre-approved.
