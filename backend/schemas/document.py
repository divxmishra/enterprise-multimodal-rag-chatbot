import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

VisibilityLiteral = Literal["organization", "department", "restricted"]


class DocumentResponse(BaseModel):
    id: uuid.UUID
    title: str
    original_filename: str
    file_type: str
    mime_type: str
    size_bytes: int
    visibility: str
    department_id: uuid.UUID | None
    uploaded_by_id: uuid.UUID | None
    status: str
    status_message: str | None
    current_version: int
    page_count: int | None
    chunk_count: int
    extraction_method: str | None
    embedding_model: str | None
    metadata: dict
    sensitive_flags: dict
    can_manage: bool = False
    indexed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def build(cls, doc, can_manage: bool) -> "DocumentResponse":
        return cls(
            id=doc.id,
            title=doc.title,
            original_filename=doc.original_filename,
            file_type=doc.file_type,
            mime_type=doc.mime_type,
            size_bytes=doc.size_bytes,
            visibility=doc.visibility,
            department_id=doc.department_id,
            uploaded_by_id=doc.uploaded_by_id,
            status=doc.status,
            status_message=doc.status_message,
            current_version=doc.current_version,
            page_count=doc.page_count,
            chunk_count=doc.chunk_count,
            extraction_method=doc.extraction_method,
            embedding_model=doc.embedding_model,
            metadata=doc.doc_metadata or {},
            sensitive_flags=doc.sensitive_flags or {},
            can_manage=can_manage,
            indexed_at=doc.indexed_at,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
        )


class DocumentList(BaseModel):
    items: list[DocumentResponse]
    total: int


class VersionResponse(BaseModel):
    version: int
    original_filename: str
    file_type: str
    size_bytes: int
    created_by_id: uuid.UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PermissionsResponse(BaseModel):
    visibility: str
    department_id: uuid.UUID | None
    user_ids: list[uuid.UUID]
    department_ids: list[uuid.UUID]


class PermissionsUpdate(BaseModel):
    visibility: VisibilityLiteral
    department_id: uuid.UUID | None = None
    user_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    department_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)


class DocumentUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class PreviewChunk(BaseModel):
    chunk_index: int
    page_number: int | None
    content: str


class PreviewResponse(BaseModel):
    document_id: uuid.UUID
    version: int
    chunks: list[PreviewChunk]
    total_chunks: int


class JobResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    document_title: str | None = None
    version: int
    status: str
    attempts: int
    max_attempts: int
    last_error: str | None
    run_after: datetime
    created_at: datetime
    finished_at: datetime | None


class IngestionErrorResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    stage: str
    message: str
    retryable: bool
    created_at: datetime

    model_config = {"from_attributes": True}
