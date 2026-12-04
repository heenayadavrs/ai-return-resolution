"""Object storage helpers — local filesystem or S3-compatible (MinIO/S3Mock)."""

from __future__ import annotations

import tempfile
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote

from app.core.errors import AppError
from app.core.settings import Settings, get_settings

JPEG_MAGIC = (b"\xff\xd8\xff",)
PNG_MAGIC = (b"\x89PNG\r\n\x1a\n",)
WEBP_MAGIC = (b"RIFF",)

_CONTENT_TYPE_MAGIC: dict[str, tuple[bytes, ...]] = {
    "image/jpeg": JPEG_MAGIC,
    "image/png": PNG_MAGIC,
    "image/webp": WEBP_MAGIC,
}


def _local_root(settings: Settings) -> Path:
    root = settings.local_upload_dir
    root.mkdir(parents=True, exist_ok=True)
    return root


def _local_path(settings: Settings, key: str) -> Path:
    path = _local_root(settings) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _minio_client(settings: Settings):
    from minio import Minio

    return Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )


def ensure_bucket(settings: Settings | None = None) -> None:
    s = settings or get_settings()
    if s.storage_backend == "local":
        _local_root(s)
        return
    client = _minio_client(s)
    if not client.bucket_exists(s.minio_bucket):
        client.make_bucket(s.minio_bucket)


def put_bytes(
    key: str,
    data: bytes,
    content_type: str,
    *,
    settings: Settings | None = None,
) -> str:
    s = settings or get_settings()
    ensure_bucket(s)
    if s.storage_backend == "local":
        path = _local_path(s, key)
        path.write_bytes(data)
        return key
    from io import BytesIO

    client = _minio_client(s)
    client.put_object(
        s.minio_bucket,
        key,
        BytesIO(data),
        length=len(data),
        content_type=content_type,
    )
    return key


def presign_put(
    key: str,
    content_type: str,
    max_bytes: int,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    s = settings or get_settings()
    if content_type not in s.allowed_content_types:
        raise AppError(
            "validation_error",
            f"Content type not allowed: {content_type}",
            422,
        )
    if max_bytes > s.upload_max_bytes:
        raise AppError(
            "validation_error",
            f"File exceeds max size of {s.upload_max_bytes} bytes",
            422,
        )
    ensure_bucket(s)
    if s.storage_backend == "local":
        # Local "presign" points at the API upload endpoint.
        return {
            "url": f"/v1/uploads/local/{quote(key, safe='/')}",
            "object_key": key,
            "headers": {"Content-Type": content_type},
            "backend": "local",
            "max_bytes": max_bytes,
        }
    client = _minio_client(s)
    url = client.presigned_put_object(s.minio_bucket, key, expires=3600)
    return {
        "url": url,
        "object_key": key,
        "headers": {"Content-Type": content_type},
        "backend": "minio",
        "max_bytes": max_bytes,
    }


def _detect_magic(head: bytes) -> str | None:
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"RIFF") and b"WEBP" in head[:16]:
        return "image/webp"
    return None


def verify_object_magic(
    key: str,
    *,
    expected_content_type: str | None = None,
    settings: Settings | None = None,
) -> str:
    s = settings or get_settings()
    if s.storage_backend == "local":
        path = _local_path(s, key)
        if not path.exists():
            raise AppError("not_found", f"Object not found: {key}", 404)
        head = path.read_bytes()[:16]
    else:
        from minio.error import S3Error

        client = _minio_client(s)
        try:
            response = client.get_object(s.minio_bucket, key)
        except S3Error as exc:
            raise AppError("not_found", f"Object not found: {key}", 404) from exc
        try:
            head = response.read(16)
        finally:
            response.close()
            response.release_conn()

    detected = _detect_magic(head)
    if detected is None:
        raise AppError(
            "validation_error",
            "Object is not a supported image (jpeg/png/webp)",
            422,
        )
    if expected_content_type and detected != expected_content_type:
        raise AppError(
            "validation_error",
            f"Expected {expected_content_type}, got {detected}",
            422,
        )
    return detected


def download_to_temp(key: str, *, settings: Settings | None = None) -> Path:
    s = settings or get_settings()
    if s.storage_backend == "local":
        path = _local_path(s, key)
        if not path.exists():
            raise AppError("not_found", f"Object not found: {key}", 404)
        return path

    from minio.error import S3Error

    client = _minio_client(s)
    suffix = Path(key).suffix or ".img"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp_path = Path(tmp.name)
    tmp.close()
    try:
        client.fget_object(s.minio_bucket, key, str(tmp_path))
    except S3Error as exc:
        tmp_path.unlink(missing_ok=True)
        raise AppError("not_found", f"Object not found: {key}", 404) from exc
    return tmp_path


def new_object_key(tenant_id: str, *, extension: str = "jpg") -> str:
    return f"tenants/{tenant_id}/uploads/{uuid.uuid4()}.{extension.lstrip('.')}"
