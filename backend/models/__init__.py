"""Import every model so SQLAlchemy and Alembic see the full metadata."""
from backend.models.audit import AuditLog
from backend.models.chat import Conversation, Message
from backend.models.chunk import DocumentChunk
from backend.models.document import (
    Document,
    DocumentPermission,
    DocumentVersion,
    IngestionError,
    ProcessingJob,
)
from backend.models.organization import Department, Organization
from backend.models.permission import Permission, Role, RolePermission, UserRole
from backend.models.token import SessionRecord
from backend.models.user import User

__all__ = [
    "AuditLog",
    "Conversation",
    "Department",
    "Document",
    "DocumentChunk",
    "DocumentPermission",
    "DocumentVersion",
    "IngestionError",
    "Message",
    "Organization",
    "Permission",
    "ProcessingJob",
    "Role",
    "RolePermission",
    "SessionRecord",
    "User",
    "UserRole",
]
