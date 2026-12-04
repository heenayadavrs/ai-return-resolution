"""Request ID, rate limiting, and access logging middleware."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.errors import error_body
from app.core.logging import get_logger, request_id_ctx
from app.core.settings import get_settings

logger = get_logger(__name__)


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request_completed",
            extra={
                "event": "http_request",
                "duration_ms": duration_ms,
            },
        )
        # Attach method/path via message for JSON formatter
        logger.info("%s %s -> %s (%.2fms)", request.method, request.url.path, getattr(response, "status_code", "?"), duration_ms)
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Redis-backed fixed-window rate limit per user and tenant."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if request.url.path in {"/health", "/ready", "/metrics"}:
            return await call_next(request)

        settings = get_settings()
        try:
            import redis as redis_lib

            client = redis_lib.from_url(settings.redis_url, decode_responses=True)
        except Exception:
            return await call_next(request)

        # Best-effort identity from Authorization is decoded later; use IP + header hints.
        tenant_hint = request.headers.get("X-Tenant-ID", "anon")
        user_hint = request.headers.get("X-User-ID", request.client.host if request.client else "anon")
        window = int(time.time() // 60)
        keys = [
            (f"rl:tenant:{tenant_hint}:{window}", settings.rate_limit_per_tenant_per_minute),
            (f"rl:user:{user_hint}:{window}", settings.rate_limit_per_user_per_minute),
        ]
        try:
            for key, limit in keys:
                count = client.incr(key)
                if count == 1:
                    client.expire(key, 120)
                if count > limit:
                    return JSONResponse(
                        status_code=429,
                        content=error_body(
                            code="rate_limited",
                            message="Rate limit exceeded",
                        ),
                    )
        except Exception:
            # Fail open if Redis is down.
            pass
        return await call_next(request)
