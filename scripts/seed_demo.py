"""Load the fictional sample documents into the public demo organization (idempotent).

Runs at container start. Does nothing when the demo organization already has documents, when
storage is not configured, or when DEMO_ENABLED is false. Only files in sample_documents/demo/
are used; they are clearly marked as fictional.

    python -m scripts.seed_demo
"""
import asyncio
import hashlib
import sys
import uuid
from pathlib import Path

from sqlalchemy import func, select

import backend.models  # noqa: F401  (register all tables)
from backend.config import settings
from backend.database import AsyncSessionLocal, engine
from backend.models.document import Document, DocumentVersion, ProcessingJob
from backend.models.organization import Organization
from backend.services.file_validation import validate_upload
from backend.services.storage import StorageNotConfigured, get_storage

SAMPLES = Path(__file__).resolve().parent.parent / "sample_documents" / "demo"

TITLES = {
    "leave_policy.txt": "Leave policy",
    "travel_policy.txt": "Travel and expense policy",
    "it_security.txt": "IT security guidelines",
    "office_locations.csv": "Office locations",
    "remote_work_policy.txt": "Remote work policy",
}


async def seed() -> str:
    if not settings.DEMO_ENABLED:
        return "Demo disabled; nothing to seed."
    try:
        storage = get_storage()
    except StorageNotConfigured:
        return "Storage not configured; demo documents not seeded."
    async with AsyncSessionLocal() as db:
        org = (await db.execute(select(Organization).where(Organization.slug == "demo"))).scalar_one_or_none()
        if org is None:
            return "No demo organization; run migrations first."
        count = (await db.execute(select(func.count()).select_from(Document).where(Document.organization_id == org.id))).scalar_one()
        if count:
            return f"Demo organization already has {count} documents."
        added = 0
        for path in sorted(SAMPLES.iterdir()):
            if path.name not in TITLES:
                continue
            data = path.read_bytes()
            kind = validate_upload(path.name, data, settings.UPLOAD_MAX_SIZE_MB * 1024 * 1024)
            doc_id = uuid.uuid4()
            key = f"orgs/{org.id}/documents/{doc_id}/v1-{uuid.uuid4().hex}.{kind.file_type}"
            await storage.put(key, data, kind.mime_type)
            sha = hashlib.sha256(data).hexdigest()
            db.add(Document(id=doc_id, organization_id=org.id, title=TITLES[path.name], original_filename=path.name,
                            file_type=kind.file_type, mime_type=kind.mime_type, size_bytes=len(data), sha256=sha,
                            visibility="organization", status="queued", current_version=1))
            await db.flush()
            db.add(DocumentVersion(document_id=doc_id, version=1, storage_key=key, original_filename=path.name,
                                   file_type=kind.file_type, mime_type=kind.mime_type, size_bytes=len(data), sha256=sha))
            db.add(ProcessingJob(document_id=doc_id, organization_id=org.id, version=1,
                                 max_attempts=settings.JOB_MAX_ATTEMPTS))
            added += 1
        await db.commit()
    return f"Seeded {added} demo documents (queued for processing)."


async def queue_reindex() -> str:
    """Re-index ready documents whose vectors are missing or from another model, once Gemini is configured."""
    from sqlalchemy import or_

    from backend.services.embeddings import model_tag
    from backend.services.gemini import get_ai

    if get_ai() is None:
        return "Gemini not configured; no re-indexing."
    async with AsyncSessionLocal() as db:
        open_jobs = select(ProcessingJob.document_id).where(ProcessingJob.status.in_(("queued", "running")))
        docs = (await db.execute(
            select(Document).where(
                Document.status == "ready",
                or_(Document.embedding_model.is_(None), Document.embedding_model != model_tag()),
                Document.id.not_in(open_jobs),
            )
        )).scalars().all()
        for d in docs:
            d.status = "queued"
            d.status_message = "Re-indexing with the current embedding model"
            db.add(ProcessingJob(document_id=d.id, organization_id=d.organization_id, version=d.current_version,
                                 max_attempts=settings.JOB_MAX_ATTEMPTS))
        await db.commit()
    return f"Queued {len(docs)} document(s) for re-indexing."


async def main() -> int:
    try:
        print(await seed())
        print(await queue_reindex())
        return 0
    except Exception as exc:  # never block startup
        print(f"Demo seeding failed: {type(exc).__name__}: {exc}")
        return 1
    finally:
        await engine.dispose()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
