# Enterprise Multimodal RAG Chatbot

## Current status: Phase 1 runnable foundation

This ZIP includes the complete **requested folder layout**, but only Phase 1 is implemented. All future-feature modules are intentionally empty placeholders. This is **not** a completed secure RAG product, and it is **not** ready for public deployment or confidential data.

### Requirements
- Windows with VS Code
- Docker Desktop running with Linux containers

### Quick start
1. Open the `enterprise-rag-chatbot` folder in VS Code.
2. Open PowerShell in VS Code.
3. Run `Copy-Item .env.example .env`.
4. Edit `.env` and replace `POSTGRES_PASSWORD` and the password inside `DATABASE_URL` with the **same** strong password. Avoid URL-special characters in the database password unless URL-encoded.
5. Generate a JWT secret: `python -c "import secrets; print(secrets.token_urlsafe(48))"` and paste into `.env`.
6. Run `docker compose up --build -d`.
7. Open http://localhost:8000 and click the two health-check buttons.
8. Open http://localhost:8000/docs for API docs.

### Useful commands
- `docker compose ps`
- `docker compose logs -f api`
- `docker compose down`
- `docker compose up --build -d`

### Test
Run from a Python environment with dependencies installed and `.env` configured:
`python -m pytest tests/test_health.py -v`

### What is actually implemented
- FastAPI app and database connection
- PostgreSQL with pgvector image
- Docker Compose and basic non-root container
- Responsive HTML/CSS/JS dashboard with working health checks and theme toggle
- Basic health test

### Not implemented yet
JWT auth, email verification, RBAC, upload/processing, malware scanning, OCR, audio transcription, classification, chunking, embeddings, vector indexing, hybrid search, reranking, LLM generation, chat history, administration, Caddy/HTTPS and EC2 deployment. Files for these modules are placeholders and intentionally contain no fake working code.

### Important
Providing an API key alone will NOT activate unfinished modules. Never expose this scaffold publicly as an enterprise security solution. Complete and test Phases 2-6 first.
