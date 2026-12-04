"""Upload presign / completion handlers."""

from __future__ import annotations

from app.core.errors import AppError
from app.core.settings import get_settings
from app.domains.ai.schemas import (
    CompleteUploadRequest,
    CompleteUploadResponse,
    PresignUploadRequest,
    PresignUploadResponse,
)
from app.domains.ai.storage import new_object_key, presign_put, verify_object_magic
from app.core.deps import AuthContext


def presign_upload(
    ctx: AuthContext,
    payload: PresignUploadRequest,
) -> PresignUploadResponse:
    settings = get_settings()
    if payload.content_type not in settings.allowed_content_types:
        raise AppError("validation_error", "Unsupported content type", 422)
    if payload.size_bytes > settings.upload_max_bytes:
        raise AppError("validation_error", "File exceeds upload limit", 422)

    ext = "jpg"
    if "png" in payload.content_type:
        ext = "png"
    elif "webp" in payload.content_type:
        ext = "webp"

    key = new_object_key(str(ctx.tenant_id), extension=ext)
    result = presign_put(
        key,
        payload.content_type,
        payload.size_bytes,
    )
    return PresignUploadResponse(
        url=result["url"],
        object_key=result["object_key"],
        headers=result["headers"],
    )


def complete_upload(
    ctx: AuthContext,
    payload: CompleteUploadRequest,
) -> CompleteUploadResponse:
    settings = get_settings()
    prefix = f"tenants/{ctx.tenant_id}/"
    if not payload.object_key.startswith(prefix):
        raise AppError("forbidden", "Object key not in tenant scope", 403)

    detected = verify_object_magic(payload.object_key)
    if detected not in settings.allowed_content_types:
        raise AppError("validation_error", "Unsupported stored image type", 422)

    return CompleteUploadResponse(object_key=payload.object_key, content_type=detected)