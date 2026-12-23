"""Audit trail. Never pass passwords, tokens or document content in `details`."""
import uuid

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.audit import AuditLog
from backend.utils.rate_limit import client_ip


def record_event(
    db: AsyncSession,
    action: str,
    *,
    request: Request | None = None,
    actor_user_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: uuid.UUID | str | None = None,
    details: dict | None = None,
) -> None:
    """Add an audit row to the caller's transaction (it is saved when the caller commits)."""
    db.add(
        AuditLog(
            action=action,
            actor_user_id=actor_user_id,
            organization_id=organization_id,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            ip_address=client_ip(request) if request is not None else None,
            details=details or {},
        )
    )
