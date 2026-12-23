"""In-process background worker (Render's free tier has no separate worker services).

Jobs live in Postgres, so they survive restarts: a job left 'running' by a killed instance is
picked up again after JOB_STALE_MINUTES. One job runs at a time to stay inside 512 MB.
"""
import asyncio
import logging

from backend.config import settings
from backend.database import AsyncSessionLocal
from backend.workers.ingestion_tasks import run_pending_jobs

logger = logging.getLogger(__name__)

_wake = asyncio.Event()
_task: asyncio.Task | None = None


def notify() -> None:
    """Wake the worker right away (called after a job is queued)."""
    _wake.set()


async def _loop() -> None:
    logger.info("Background worker started")
    while True:
        try:
            await run_pending_jobs(AsyncSessionLocal)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Worker loop error")
        try:
            await asyncio.wait_for(_wake.wait(), timeout=settings.WORKER_POLL_SECONDS)
        except asyncio.TimeoutError:
            pass
        _wake.clear()


def start() -> None:
    global _task
    if settings.WORKER_ENABLED and settings.APP_ENV != "test" and _task is None:
        _task = asyncio.create_task(_loop(), name="ingestion-worker")


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
        _task = None
