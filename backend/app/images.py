"""Image upload helpers — validate type/size, store locally, never log base64."""

from __future__ import annotations

import base64
import hashlib
import re
import uuid
from pathlib import Path

from fastapi import HTTPException

from app.config import get_settings

_DATA_URL_RE = re.compile(r"^data:(image/(?:jpeg|png|webp));base64,(.+)$", re.DOTALL)


def decode_and_store_image(image_base64: str, *, prefix: str = "evidence") -> Path:
    settings = get_settings()
    raw = image_base64.strip()
    content_type = "image/jpeg"

    match = _DATA_URL_RE.match(raw)
    if match:
        content_type = match.group(1)
        raw = match.group(2)

    if content_type not in settings.allowed_image_types:
        raise HTTPException(status_code=400, detail=f"Unsupported image type: {content_type}")

    try:
        data = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid base64 image payload") from exc

    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Empty image payload")
    if len(data) > settings.max_image_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"Image exceeds max size of {settings.max_image_bytes} bytes",
        )

    ext = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }[content_type]

    digest = hashlib.sha256(data).hexdigest()[:12]
    filename = f"{prefix}_{uuid.uuid4().hex[:8]}_{digest}{ext}"
    path = settings.evidence_dir / filename
    path.write_bytes(data)
    return path
