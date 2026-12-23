"""Document upload, listing, preview, download, versions, permissions, deletion and reprocessing.

Every read goes through `readable_documents_condition`, every change through `can_manage_document`.
Documents the user may not read return 404, never 403, so their existence is not revealed.
"""
import hashlib
import logging
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import settings
from backend.database import get_db
from backend.dependencies import get_current_user, require_permission
from backend.models.chunk import DocumentChunk
from backend.models.document import (
    Document,
    DocumentPermission,
    DocumentStatus,
    DocumentVersion,
    IngestionError,
    JobStatus,
    ProcessingJob,
    Visibility,
)
from backend.models.organization import Department
from backend.models.user import User
from backend.schemas.document import (
    DocumentList,
    DocumentResponse,
    DocumentUpdate,
    IngestionErrorResponse,
    JobResponse,
    PermissionsResponse,
    PermissionsUpdate,
    PreviewChunk,
    PreviewResponse,
    VersionResponse,
)
from backend.services.audit_service import record_event
from backend.services.authorization import (
    Perm,
    can_manage_document,
    is_department_document_admin,
    is_org_wide_document_admin,
    readable_documents_condition,
)
from backend.services.file_validation import FileValidationError, sanitize_filename, validate_upload
from backend.services.storage import StorageError, StorageNotConfigured, get_storage
from backend.utils.rate_limit import limiter
from backend.workers import worker

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/documents", tags=["Documents"])
jobs_router = APIRouter(prefix="/api/admin/jobs", tags=["Processing jobs"])

READ = Depends(require_permission(Perm.DOCUMENTS_READ))
UPLOAD = Depends(require_permission(Perm.DOCUMENTS_UPLOAD))


# ---------- helpers ----------

async def _readable(db: AsyncSession, user: User, document_id: uuid.UUID) -> Document:
    doc = (
        await db.execute(select(Document).where(Document.id == document_id, readable_documents_condition(user)))
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


async def _manageable(db: AsyncSession, user: User, document_id: uuid.UUID) -> Document:
    doc = await _readable(db, user, document_id)
    if not can_manage_document(user, doc):
        raise HTTPException(status_code=403, detail="You cannot change this document")
    return doc


async def _read_limited(file: UploadFile) -> bytes:
    max_bytes = settings.UPLOAD_MAX_SIZE_MB * 1024 * 1024
    parts, size = [], 0
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > max_bytes:
            raise HTTPException(status_code=413, detail=f"The file is larger than {settings.UPLOAD_MAX_SIZE_MB} MB")
        parts.append(chunk)
    return b"".join(parts)


async def _check_department(db: AsyncSession, user: User, department_id: uuid.UUID) -> None:
    dept = await db.get(Department, department_id)
    if dept is None or dept.organization_id != user.organization_id:
        raise HTTPException(status_code=400, detail="Unknown department")


async def _resolve_visibility(
    db: AsyncSession, user: User, visibility: str, department_id: uuid.UUID | None
) -> tuple[str, uuid.UUID | None]:
    if visibility not in {v.value for v in Visibility}:
        raise HTTPException(status_code=422, detail="visibility must be organization, department or restricted")
    if visibility == Visibility.DEPARTMENT.value:
        department_id = department_id or user.department_id
        if department_id is None:
            raise HTTPException(status_code=400, detail="Choose a department for department-only documents")
    if department_id is not None:
        await _check_department(db, user, department_id)
        if not is_org_wide_document_admin(user) and department_id != user.department_id:
            raise HTTPException(status_code=403, detail="You can only share with your own department")
    return visibility, department_id


def _storage_or_503():
    try:
        return get_storage()
    except StorageNotConfigured:
        raise HTTPException(status_code=503, detail="Document storage is not configured yet")


def _storage_key(org_id: uuid.UUID, doc_id: uuid.UUID, version: int, file_type: str) -> str:
    # Never derived from the user's filename.
    return f"orgs/{org_id}/documents/{doc_id}/v{version}-{uuid.uuid4().hex}.{file_type}"


def _queue(db: AsyncSession, doc: Document) -> None:
    db.add(
        ProcessingJob(
            document_id=doc.id,
            organization_id=doc.organization_id,
            version=doc.current_version,
            max_attempts=settings.JOB_MAX_ATTEMPTS,
        )
    )


async def _cancel_open_jobs(db: AsyncSession, doc_id: uuid.UUID) -> None:
    jobs = (
        await db.execute(
            select(ProcessingJob).where(ProcessingJob.document_id == doc_id, ProcessingJob.status == "queued")
        )
    ).scalars()
    for job in jobs:
        job.status, job.last_error = JobStatus.CANCELLED.value, "Replaced by a newer job"


async def _validated_file(file: UploadFile) -> tuple[bytes, str, object]:
    data = await _read_limited(file)
    filename = sanitize_filename(file.filename)
    try:
        kind = validate_upload(filename, data, settings.UPLOAD_MAX_SIZE_MB * 1024 * 1024)
    except FileValidationError as exc:
        raise HTTPException(status_code=415, detail=str(exc))
    return data, filename, kind


async def _duplicate_check(db: AsyncSession, user: User, sha256: str) -> None:
    existing = (
        await db.execute(
            select(Document).where(Document.organization_id == user.organization_id, Document.sha256 == sha256)
        )
    ).scalars().first()
    if existing is None:
        return
    readable = (
        await db.execute(select(Document.id).where(Document.id == existing.id, readable_documents_condition(user)))
    ).scalar_one_or_none()
    detail = {"message": "This file has already been uploaded to your organization"}
    if readable:
        detail["document_id"] = str(existing.id)
    raise HTTPException(status_code=409, detail=detail)


# ---------- endpoints ----------

@router.post("", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(None, max_length=255),
    visibility: str = Form("organization"),
    department_id: uuid.UUID | None = Form(None),
    current_user: User = UPLOAD,
    db: AsyncSession = Depends(get_db),
):
    limiter.hit(f"upload:{current_user.id}", settings.UPLOAD_RATE_LIMIT_PER_MINUTE, 60)
    storage = _storage_or_503()
    visibility, department_id = await _resolve_visibility(db, current_user, visibility, department_id)
    data, filename, kind = await _validated_file(file)
    sha256 = hashlib.sha256(data).hexdigest()
    await _duplicate_check(db, current_user, sha256)

    doc_id = uuid.uuid4()
    key = _storage_key(current_user.organization_id, doc_id, 1, kind.file_type)
    try:
        await storage.put(key, data, kind.mime_type)
    except StorageError:
        raise HTTPException(status_code=502, detail="Could not store the file. Please try again.")

    doc = Document(
        id=doc_id,
        organization_id=current_user.organization_id,
        department_id=department_id,
        uploaded_by_id=current_user.id,
        title=(title or "").strip() or filename.rsplit(".", 1)[0][:255],
        original_filename=filename,
        file_type=kind.file_type,
        mime_type=kind.mime_type,
        size_bytes=len(data),
        sha256=sha256,
        visibility=visibility,
        status=DocumentStatus.QUEUED.value,
        current_version=1,
    )
    db.add(doc)
    db.add(
        DocumentVersion(
            document_id=doc_id, version=1, storage_key=key, original_filename=filename, file_type=kind.file_type,
            mime_type=kind.mime_type, size_bytes=len(data), sha256=sha256, created_by_id=current_user.id,
        )
    )
    await db.flush()
    _queue(db, doc)
    record_event(
        db, "document.upload", request=request, actor_user_id=current_user.id,
        organization_id=current_user.organization_id, target_type="document", target_id=doc_id,
        details={"file_type": kind.file_type, "size_bytes": len(data), "visibility": visibility},
    )
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        try:
            await storage.delete(key)
        except StorageError:
            logger.warning("Orphaned upload %s could not be removed", key)
        raise
    await db.refresh(doc)
    worker.notify()
    return DocumentResponse.build(doc, True)


@router.get("", response_model=DocumentList)
async def list_documents(
    q: str | None = Query(None, max_length=200),
    status_filter: str | None = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = READ,
    db: AsyncSession = Depends(get_db),
):
    conditions = [readable_documents_condition(current_user)]
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = "%" + escaped + "%"
        conditions.append(or_(Document.title.ilike(like), Document.original_filename.ilike(like)))
    if status_filter:
        conditions.append(Document.status == status_filter)
    where = and_(*conditions)
    total = (await db.execute(select(func.count()).select_from(Document).where(where))).scalar_one()
    docs = (
        await db.execute(select(Document).where(where).order_by(Document.created_at.desc()).limit(limit).offset(offset))
    ).scalars()
    return DocumentList(items=[DocumentResponse.build(d, can_manage_document(current_user, d)) for d in docs], total=total)


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(document_id: uuid.UUID, current_user: User = READ, db: AsyncSession = Depends(get_db)):
    doc = await _readable(db, current_user, document_id)
    return DocumentResponse.build(doc, can_manage_document(current_user, doc))


@router.patch("/{document_id}", response_model=DocumentResponse)
async def rename_document(
    document_id: uuid.UUID, body: DocumentUpdate, request: Request,
    current_user: User = READ, db: AsyncSession = Depends(get_db),
):
    doc = await _manageable(db, current_user, document_id)
    doc.title = body.title.strip()
    record_event(db, "document.rename", request=request, actor_user_id=current_user.id,
                 organization_id=doc.organization_id, target_type="document", target_id=doc.id)
    await db.commit()
    await db.refresh(doc)
    return DocumentResponse.build(doc, True)


@router.get("/{document_id}/preview", response_model=PreviewResponse)
async def preview_document(
    document_id: uuid.UUID,
    limit: int = Query(20, ge=1, le=100),
    current_user: User = READ,
    db: AsyncSession = Depends(get_db),
):
    doc = await _readable(db, current_user, document_id)
    total = (
        await db.execute(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == doc.id))
    ).scalar_one()
    rows = (
        await db.execute(
            select(DocumentChunk).where(DocumentChunk.document_id == doc.id).order_by(DocumentChunk.chunk_index).limit(limit)
        )
    ).scalars()
    return PreviewResponse(
        document_id=doc.id, version=doc.current_version, total_chunks=total,
        chunks=[PreviewChunk(chunk_index=c.chunk_index, page_number=c.page_number, content=c.content) for c in rows],
    )


@router.get("/{document_id}/download")
async def download_document(
    document_id: uuid.UUID,
    request: Request,
    version: int | None = Query(None, ge=1),
    inline: bool = False,
    current_user: User = READ,
    db: AsyncSession = Depends(get_db),
):
    doc = await _readable(db, current_user, document_id)
    wanted = version or doc.current_version
    if wanted != doc.current_version and not can_manage_document(current_user, doc):
        raise HTTPException(status_code=403, detail="Only document managers can download older versions")
    ver = (
        await db.execute(
            select(DocumentVersion).where(DocumentVersion.document_id == doc.id, DocumentVersion.version == wanted)
        )
    ).scalar_one_or_none()
    if ver is None:
        raise HTTPException(status_code=404, detail="Version not found")
    try:
        data = await _storage_or_503().get(ver.storage_key)
    except StorageError:
        raise HTTPException(status_code=502, detail="The stored file could not be read")
    record_event(db, "document.download", request=request, actor_user_id=current_user.id,
                 organization_id=doc.organization_id, target_type="document", target_id=doc.id,
                 details={"version": wanted})
    await db.commit()
    disposition = "inline" if inline and ver.file_type in ("pdf", "png", "jpg", "txt", "wav", "mp3", "m4a") else "attachment"
    fallback = "".join(ch if ch.isascii() and ch not in '"\\' else "_" for ch in ver.original_filename)
    return Response(
        content=data,
        media_type=ver.mime_type,
        headers={
            "Content-Disposition": f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quote(ver.original_filename)}",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{document_id}/versions", response_model=list[VersionResponse])
async def list_versions(document_id: uuid.UUID, current_user: User = READ, db: AsyncSession = Depends(get_db)):
    doc = await _readable(db, current_user, document_id)
    rows = (
        await db.execute(
            select(DocumentVersion).where(DocumentVersion.document_id == doc.id).order_by(DocumentVersion.version.desc())
        )
    ).scalars()
    return list(rows)


@router.post("/{document_id}/versions", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_new_version(
    document_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = UPLOAD,
    db: AsyncSession = Depends(get_db),
):
    limiter.hit(f"upload:{current_user.id}", settings.UPLOAD_RATE_LIMIT_PER_MINUTE, 60)
    doc = await _manageable(db, current_user, document_id)
    storage = _storage_or_503()
    data, filename, kind = await _validated_file(file)
    sha256 = hashlib.sha256(data).hexdigest()
    if sha256 == doc.sha256:
        raise HTTPException(status_code=409, detail={"message": "This file is identical to the current version"})
    new_version = doc.current_version + 1
    key = _storage_key(doc.organization_id, doc.id, new_version, kind.file_type)
    try:
        await storage.put(key, data, kind.mime_type)
    except StorageError:
        raise HTTPException(status_code=502, detail="Could not store the file. Please try again.")
    db.add(
        DocumentVersion(
            document_id=doc.id, version=new_version, storage_key=key, original_filename=filename,
            file_type=kind.file_type, mime_type=kind.mime_type, size_bytes=len(data), sha256=sha256,
            created_by_id=current_user.id,
        )
    )
    await _cancel_open_jobs(db, doc.id)
    doc.current_version = new_version
    doc.original_filename, doc.file_type, doc.mime_type = filename, kind.file_type, kind.mime_type
    doc.size_bytes, doc.sha256 = len(data), sha256
    doc.status, doc.status_message = DocumentStatus.QUEUED.value, None
    _queue(db, doc)
    record_event(db, "document.version_upload", request=request, actor_user_id=current_user.id,
                 organization_id=doc.organization_id, target_type="document", target_id=doc.id,
                 details={"version": new_version, "file_type": kind.file_type})
    await db.commit()
    await db.refresh(doc)
    worker.notify()
    return DocumentResponse.build(doc, True)


@router.post("/{document_id}/reprocess", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def reprocess_document(
    document_id: uuid.UUID, request: Request, current_user: User = READ, db: AsyncSession = Depends(get_db)
):
    doc = await _manageable(db, current_user, document_id)
    await _cancel_open_jobs(db, doc.id)
    doc.status, doc.status_message = DocumentStatus.QUEUED.value, None
    _queue(db, doc)
    record_event(db, "document.reprocess", request=request, actor_user_id=current_user.id,
                 organization_id=doc.organization_id, target_type="document", target_id=doc.id)
    await db.commit()
    await db.refresh(doc)
    worker.notify()
    return DocumentResponse.build(doc, True)


@router.get("/{document_id}/permissions", response_model=PermissionsResponse)
async def get_permissions(document_id: uuid.UUID, current_user: User = READ, db: AsyncSession = Depends(get_db)):
    doc = await _manageable(db, current_user, document_id)
    return PermissionsResponse(
        visibility=doc.visibility,
        department_id=doc.department_id,
        user_ids=[p.user_id for p in doc.permissions if p.user_id],
        department_ids=[p.department_id for p in doc.permissions if p.department_id],
    )


@router.put("/{document_id}/permissions", response_model=PermissionsResponse)
async def set_permissions(
    document_id: uuid.UUID, body: PermissionsUpdate, request: Request,
    current_user: User = READ, db: AsyncSession = Depends(get_db),
):
    doc = await _manageable(db, current_user, document_id)
    visibility, department_id = await _resolve_visibility(db, current_user, body.visibility, body.department_id)
    if is_department_document_admin(current_user) and not is_org_wide_document_admin(current_user):
        # A department admin may not move a document out of their department.
        department_id = department_id or current_user.department_id

    user_ids, dept_ids = set(body.user_ids), set(body.department_ids)
    if user_ids:
        found = set(
            (await db.execute(select(User.id).where(User.id.in_(user_ids), User.organization_id == doc.organization_id))).scalars()
        )
        if found != user_ids:
            raise HTTPException(status_code=400, detail="Unknown user in grants")
    if dept_ids:
        found = set(
            (await db.execute(
                select(Department.id).where(Department.id.in_(dept_ids), Department.organization_id == doc.organization_id)
            )).scalars()
        )
        if found != dept_ids:
            raise HTTPException(status_code=400, detail="Unknown department in grants")

    before = {"visibility": doc.visibility, "grants": len(doc.permissions)}
    doc.visibility, doc.department_id = visibility, department_id
    await db.execute(delete(DocumentPermission).where(DocumentPermission.document_id == doc.id))
    for uid in user_ids:
        db.add(DocumentPermission(document_id=doc.id, user_id=uid, granted_by_id=current_user.id))
    for did in dept_ids:
        db.add(DocumentPermission(document_id=doc.id, department_id=did, granted_by_id=current_user.id))
    record_event(db, "document.permissions_change", request=request, actor_user_id=current_user.id,
                 organization_id=doc.organization_id, target_type="document", target_id=doc.id,
                 details={"before": before, "after": {"visibility": visibility, "users": len(user_ids),
                                                      "departments": len(dept_ids)}})
    await db.commit()
    return PermissionsResponse(visibility=visibility, department_id=department_id,
                               user_ids=sorted(user_ids), department_ids=sorted(dept_ids))


@router.get("/{document_id}/errors", response_model=list[IngestionErrorResponse])
async def document_errors(document_id: uuid.UUID, current_user: User = READ, db: AsyncSession = Depends(get_db)):
    doc = await _manageable(db, current_user, document_id)
    rows = (
        await db.execute(
            select(IngestionError).where(IngestionError.document_id == doc.id).order_by(IngestionError.created_at.desc()).limit(50)
        )
    ).scalars()
    return list(rows)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID, request: Request, current_user: User = READ, db: AsyncSession = Depends(get_db)
):
    doc = await _manageable(db, current_user, document_id)
    keys = list(
        (await db.execute(select(DocumentVersion.storage_key).where(DocumentVersion.document_id == doc.id))).scalars()
    )
    record_event(db, "document.delete", request=request, actor_user_id=current_user.id,
                 organization_id=doc.organization_id, target_type="document", target_id=doc.id,
                 details={"title": doc.title[:100], "versions": len(keys)})
    # Chunks, versions, grants and jobs cascade, so the content leaves the search index in this commit.
    await db.delete(doc)
    await db.commit()
    try:
        storage = get_storage()
        for key in keys:
            await storage.delete(key)
    except (StorageError, StorageNotConfigured):
        logger.warning("Document %s deleted, but %s stored file(s) could not be removed", document_id, len(keys))
    return Response(status_code=204)


# ---------- processing jobs (admins) ----------

@jobs_router.get("", response_model=list[JobResponse])
async def list_jobs(
    status_filter: str | None = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_permission(Perm.DOCUMENTS_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(ProcessingJob, Document.title)
        .join(Document, Document.id == ProcessingJob.document_id)
        .where(ProcessingJob.organization_id == current_user.organization_id)
    )
    if not is_org_wide_document_admin(current_user):
        query = query.where(Document.department_id == current_user.department_id)
    if status_filter:
        query = query.where(ProcessingJob.status == status_filter)
    rows = (await db.execute(query.order_by(ProcessingJob.created_at.desc()).limit(limit))).all()
    return [
        JobResponse(
            id=j.id, document_id=j.document_id, document_title=title, version=j.version, status=j.status,
            attempts=j.attempts, max_attempts=j.max_attempts, last_error=j.last_error, run_after=j.run_after,
            created_at=j.created_at, finished_at=j.finished_at,
        )
        for j, title in rows
    ]
