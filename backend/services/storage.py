"""Private document storage.

Production: any S3-compatible bucket (Backblaze B2, Cloudflare R2, AWS S3), configured with the
S3_* environment variables. The bucket must be private; files are only ever served through the
API after a permission check.

Development/test: a local folder, used only when no bucket is configured and APP_ENV is not
production (Render's container disk is ephemeral, so it must never hold real documents).
"""
import logging
from pathlib import Path
from typing import Protocol

from starlette.concurrency import run_in_threadpool

from backend.config import settings

logger = logging.getLogger(__name__)


class StorageError(Exception):
    pass


class StorageNotConfigured(StorageError):
    pass


class Storage(Protocol):
    name: str

    async def put(self, key: str, data: bytes, content_type: str) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...
    async def check(self) -> bool: ...


class LocalStorage:
    name = "local"

    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise StorageError("Invalid storage key")
        return path

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        await run_in_threadpool(path.write_bytes, data)

    async def get(self, key: str) -> bytes:
        try:
            return await run_in_threadpool(self._path(key).read_bytes)
        except FileNotFoundError as exc:
            raise StorageError("Stored file is missing") from exc

    async def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    async def check(self) -> bool:
        self.root.mkdir(parents=True, exist_ok=True)
        return True


class S3Storage:
    name = "s3"

    def __init__(self) -> None:
        import boto3
        from botocore.config import Config

        self.bucket = settings.S3_BUCKET
        self.last_error: str | None = None
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            region_name=settings.S3_REGION or None,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID or None,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY or None,
            config=Config(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=10,
                read_timeout=60,
                # Newer boto3 adds CRC checksums some S3-compatible providers reject.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        try:
            await run_in_threadpool(
                self._client.put_object, Bucket=self.bucket, Key=key, Body=data, ContentType=content_type
            )
        except Exception as exc:  # botocore raises many types; never leak credentials in messages
            logger.error("Storage upload failed: %s", type(exc).__name__)
            raise StorageError("Could not store the file") from exc

    async def get(self, key: str) -> bytes:
        try:
            obj = await run_in_threadpool(self._client.get_object, Bucket=self.bucket, Key=key)
            return await run_in_threadpool(obj["Body"].read)
        except Exception as exc:
            logger.error("Storage download failed: %s", type(exc).__name__)
            raise StorageError("Could not read the stored file") from exc

    async def delete(self, key: str) -> None:
        try:
            await run_in_threadpool(self._client.delete_object, Bucket=self.bucket, Key=key)
        except Exception as exc:
            logger.error("Storage delete failed: %s", type(exc).__name__)
            raise StorageError("Could not delete the stored file") from exc

    async def check(self) -> bool:
        try:
            # ListObjects works with keys restricted to one bucket (HeadBucket may not).
            await run_in_threadpool(self._client.list_objects_v2, Bucket=self.bucket, MaxKeys=1)
            self.last_error = None
            return True
        except Exception as exc:
            # Only the error class and S3 error code: never the message (may echo request details).
            code = getattr(exc, "response", {}).get("Error", {}).get("Code") if hasattr(exc, "response") else None
            self.last_error = f"{type(exc).__name__}{f' ({code})' if code else ''}"
            logger.warning("Storage check failed: %s", self.last_error)
            return False


_storage: Storage | None = None


def storage_configured() -> bool:
    return bool(settings.S3_BUCKET) or not settings.is_production


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        if settings.S3_BUCKET:
            if not (settings.S3_ACCESS_KEY_ID and settings.S3_SECRET_ACCESS_KEY):
                raise StorageNotConfigured("S3 credentials are not set")
            _storage = S3Storage()
        elif not settings.is_production:
            _storage = LocalStorage(settings.LOCAL_STORAGE_DIR)
        else:
            raise StorageNotConfigured("Document storage is not configured")
    return _storage


def set_storage(storage: Storage | None) -> None:
    """Test hook."""
    global _storage
    _storage = storage
