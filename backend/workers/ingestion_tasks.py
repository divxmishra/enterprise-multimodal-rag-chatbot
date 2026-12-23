"""The ingestion job: download -> parse/OCR/transcribe -> detect sensitive data -> chunk -> embed -> store.

Everything that changes the index happens in one transaction, so a document never ends up half
indexed, and replacing a version swaps old chunks for new ones atomically.
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.config import settings
from backend.models.chunk import DocumentChunk
from backend.models.document import (
    Document,
    DocumentStatus,
    DocumentVersion,
    IngestionError,
    JobStatus,
    ProcessingJob,
)
from backend.services import sensitive_detector
from backend.services.chunker import chunk_pages
from backend.services.document_parser import ParseError, parse_document
from backend.services.embeddings import embed_documents, model_tag
from backend.services.gemini import AIError, AINotConfigured, get_ai
from backend.services.storage import StorageError, StorageNotConfigured, get_storage

logger = logging.getLogger(__name__)

CLAIM_SQL = text(
    """
    UPDATE processing_jobs SET status = 'running', locked_at = now(), attempts = attempts + 1, updated_at = now()
    WHERE id = (
        SELECT id FROM processing_jobs
        WHERE (status = 'queued' AND run_after <= now())
           OR (status = 'running' AND locked_at < now() - make_interval(mins => :stale) AND attempts < max_attempts)
        ORDER BY created_at
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    RETURNING id
    """
)
# A job interrupted (e.g. by a restart or out-of-memory kill) on its last attempt is given up on.
GIVE_UP_SQL = text(
    """
    WITH dead AS (
        UPDATE processing_jobs
        SET status = 'failed', finished_at = now(), updated_at = now(),
            last_error = 'Processing was interrupted too many times (the file may be too large)'
        WHERE status = 'running' AND locked_at < now() - make_interval(mins => :stale) AND attempts >= max_attempts
        RETURNING document_id, version
    )
    UPDATE documents d SET status = 'failed', updated_at = now(),
        status_message = 'Processing was interrupted too many times (the file may be too large)'
    FROM dead WHERE d.id = dead.document_id AND d.current_version = dead.version
    """
)


class JobFailure(Exception):
    def __init__(self, stage: str, message: str, retryable: bool) -> None:
        super().__init__(message)
        self.stage = stage
        self.retryable = retryable


async def claim_job(session_factory: async_sessionmaker[AsyncSession]) -> uuid.UUID | None:
    async with session_factory() as db:
        await db.execute(GIVE_UP_SQL, {"stale": settings.JOB_STALE_MINUTES})
        job_id = (await db.execute(CLAIM_SQL, {"stale": settings.JOB_STALE_MINUTES})).scalar_one_or_none()
        await db.commit()
        return job_id


async def _extract(document: Document, version: DocumentVersion):
    try:
        data = await get_storage().get(version.storage_key)
    except (StorageError, StorageNotConfigured) as exc:
        raise JobFailure("download", str(exc), retryable=not isinstance(exc, StorageNotConfigured)) from exc
    try:
        return await parse_document(version.file_type, version.mime_type, data, get_ai())
    except AINotConfigured as exc:
        raise JobFailure("extract", "This file needs OCR or transcription, but Gemini is not configured", False) from exc
    except AIError as exc:
        raise JobFailure("extract", str(exc), exc.retryable) from exc
    except ParseError as exc:
        raise JobFailure("extract", str(exc), False) from exc


async def process_job(session_factory: async_sessionmaker[AsyncSession], job_id: uuid.UUID) -> str:
    """Run one claimed job. Returns the final job status."""
    async with session_factory() as db:
        job = await db.get(ProcessingJob, job_id)
        if job is None:
            return "missing"
        document = await db.get(Document, job.document_id)
        if document is None or document.current_version != job.version:
            job.status, job.finished_at = JobStatus.CANCELLED.value, _now()
            job.last_error = "Superseded by a newer version" if document else "Document deleted"
            await db.commit()
            return job.status
        version = (
            await db.execute(
                select(DocumentVersion).where(
                    DocumentVersion.document_id == document.id, DocumentVersion.version == job.version
                )
            )
        ).scalar_one()
        document.status, document.status_message = DocumentStatus.PROCESSING.value, None
        await db.commit()

        try:
            parsed = await _extract(document, version)
            pages = [(p, t) for p, t in parsed.pages if t.strip()]
            if not pages:
                raise JobFailure("extract", "No text could be extracted from this file", False)
            chunks = chunk_pages(pages, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP)
            flags = sensitive_detector.detect(parsed.text)

            vectors: list[list[float]] | None = None
            ai = get_ai()
            if ai is not None:
                try:
                    vectors = await embed_documents(ai, [c.content for c in chunks])
                except AIError as exc:
                    raise JobFailure("embed", str(exc), exc.retryable) from exc
        except JobFailure as failure:
            return await _fail(db, job, document, failure)

        # Atomic swap of the index for this document.
        await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
        tag = model_tag() if vectors is not None else None
        for i, c in enumerate(chunks):
            db.add(
                DocumentChunk(
                    document_id=document.id,
                    organization_id=document.organization_id,
                    version=job.version,
                    chunk_index=c.index,
                    page_number=c.page_number,
                    content=c.content,
                    char_count=len(c.content),
                    embedding=vectors[i] if vectors is not None else None,
                    embedding_model=tag,
                )
            )
        document.status = DocumentStatus.READY.value
        document.status_message = None if vectors is not None else "Indexed for keyword search only (Gemini not configured)"
        document.chunk_count = len(chunks)
        document.page_count = parsed.metadata.get("page_count")
        document.extraction_method = parsed.method
        document.embedding_model = tag
        document.doc_metadata = {k: v for k, v in parsed.metadata.items() if v is not None}
        document.sensitive_flags = flags
        document.indexed_at = _now()
        job.status, job.finished_at, job.last_error = JobStatus.DONE.value, _now(), None
        await db.commit()
        logger.info("Indexed document %s v%s: %s chunks", document.id, job.version, len(chunks))
        return job.status


async def _fail(db: AsyncSession, job: ProcessingJob, document: Document, failure: JobFailure) -> str:
    message = str(failure)[:500]
    db.add(IngestionError(document_id=document.id, job_id=job.id, stage=failure.stage, message=message,
                          retryable=failure.retryable))
    job.last_error = message
    if failure.retryable and job.attempts < job.max_attempts:
        job.status = JobStatus.QUEUED.value
        job.run_after = _now() + timedelta(seconds=30 * 2 ** (job.attempts - 1))
        job.locked_at = None
        document.status = DocumentStatus.QUEUED.value
        document.status_message = f"Retrying after an error: {message}"[:500]
    else:
        job.status, job.finished_at = JobStatus.FAILED.value, _now()
        document.status = DocumentStatus.FAILED.value
        document.status_message = message
    await db.commit()
    logger.warning("Ingestion of %s failed at %s: %s", document.id, failure.stage, message)
    return job.status


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def run_pending_jobs(session_factory: async_sessionmaker[AsyncSession], limit: int = 50) -> int:
    """Process queued jobs until none are due (used by the worker loop and by tests)."""
    done = 0
    while done < limit:
        job_id = await claim_job(session_factory)
        if job_id is None:
            break
        try:
            await process_job(session_factory, job_id)
        except Exception:  # never let one bad job stop the worker
            logger.exception("Unexpected error while processing job %s", job_id)
            async with session_factory() as db:
                job = await db.get(ProcessingJob, job_id)
                if job is not None:
                    document = await db.get(Document, job.document_id)
                    if document is not None:
                        await _fail(db, job, document, JobFailure("internal", "Unexpected processing error", True))
        done += 1
    return done
