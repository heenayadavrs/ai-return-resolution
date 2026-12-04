"""Redis Streams consumer for analysis jobs."""

from __future__ import annotations

import json
import logging
import random
import time
from typing import Any
from uuid import UUID

import redis
from sqlalchemy.orm import Session

from app.core.db import session_scope, set_tenant_context
from app.core.settings import get_settings
from app.domains.ai.provider import VisionProvider
from app.domains.ai.service import run_analysis_for_case
from app.domains.models import FailedJob, ReturnCase, ReturnCaseStatus
from app.domains.returns import repository as repo
from app.domains.returns.transitions import apply_transition
from app.core.permissions import Role
from app.worker.circuit import CircuitBreaker, build_circuit_breaker

logger = logging.getLogger(__name__)


def _redis_client() -> redis.Redis:
    return redis.Redis.from_url(
        get_settings().redis_url,
        decode_responses=True,
        socket_timeout=30,
        socket_connect_timeout=5,
    )


def ensure_consumer_group(r: redis.Redis) -> None:
    settings = get_settings()
    try:
        r.xgroup_create(
            settings.analysis_stream,
            settings.analysis_group,
            id="0",
            mkstream=True,
        )
    except redis.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


def _parse_payload(raw: str) -> dict[str, Any]:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def _backoff_seconds(attempt: int, base: float = 1.0, cap: float = 60.0) -> float:
    exp = min(cap, base * (2 ** max(attempt - 1, 0)))
    jitter = random.uniform(0, exp * 0.25)
    return exp + jitter


def _record_failed_job(
    session: Session,
    *,
    tenant_id: UUID,
    job_type: str,
    payload: dict[str, Any],
    attempts: int,
    error: str,
) -> None:
    session.add(
        FailedJob(
            tenant_id=tenant_id,
            job_type=job_type,
            payload=payload,
            attempts=attempts,
            last_error=error,
        )
    )
    session.flush()


def process_analysis_message(
    fields: dict[str, str],
    provider: VisionProvider,
    breaker: CircuitBreaker,
) -> None:
    tenant_id = UUID(fields["tenant_id"])
    payload = _parse_payload(fields.get("payload", "{}"))
    case_id_raw = payload.get("return_case_id") or fields.get("aggregate_id")
    if not case_id_raw:
        logger.warning("Analysis message missing return_case_id: %s", fields)
        return
    case_id = UUID(str(case_id_raw))

    with session_scope(tenant_id=tenant_id) as session:
        set_tenant_context(session, tenant_id)
        case = repo.get_case(session, case_id)
        if case is None:
            logger.warning("Case %s not found for tenant %s", case_id, tenant_id)
            return
        if case.status == ReturnCaseStatus.submitted:
            apply_transition(
                case.status,
                ReturnCaseStatus.analyzing,
                Role.admin,
                system=True,
            )
            repo.update_case_versioned(
                session,
                case.id,
                version=case.version,
                values={"status": ReturnCaseStatus.analyzing},
            )
        run_analysis_for_case(session, case_id, tenant_id, provider, breaker)


def handle_stream_fields(
    fields: dict[str, str],
    *,
    provider: VisionProvider,
    breaker: CircuitBreaker,
    attempt: int = 1,
) -> None:
    settings = get_settings()
    event_type = fields.get("event_type", "")
    if event_type not in {"return.submitted", "analysis.requested"}:
        logger.debug("Skipping event type %s", event_type)
        return
    try:
        process_analysis_message(fields, provider, breaker)
    except Exception as exc:
        if attempt >= settings.job_max_attempts:
            tenant_id = UUID(fields["tenant_id"])
            payload = _parse_payload(fields.get("payload", "{}"))
            with session_scope(tenant_id=tenant_id, owner=True) as session:
                _record_failed_job(
                    session,
                    tenant_id=tenant_id,
                    job_type="analysis",
                    payload={"fields": fields, "payload": payload},
                    attempts=attempt,
                    error=str(exc),
                )
            raise
        delay = _backoff_seconds(attempt)
        logger.warning(
            "Analysis job failed (attempt %d/%d), retry in %.1fs: %s",
            attempt,
            settings.job_max_attempts,
            delay,
            exc,
        )
        time.sleep(delay)
        handle_stream_fields(
            fields,
            provider=provider,
            breaker=breaker,
            attempt=attempt + 1,
        )


def consume_once(
    r: redis.Redis,
    *,
    provider: VisionProvider,
    breaker: CircuitBreaker,
    block_ms: int = 5000,
) -> int:
    settings = get_settings()
    ensure_consumer_group(r)
    messages = r.xreadgroup(
        settings.analysis_group,
        settings.analysis_consumer,
        {settings.analysis_stream: ">"},
        count=10,
        block=block_ms,
    )
    processed = 0
    if not messages:
        return 0
    for _stream, entries in messages:
        for message_id, fields in entries:
            try:
                handle_stream_fields(fields, provider=provider, breaker=breaker)
            except Exception as exc:
                logger.error("Job failed permanently for %s: %s", message_id, exc)
            r.xack(settings.analysis_stream, settings.analysis_group, message_id)
            processed += 1
    return processed


def consume_loop(
    provider: VisionProvider,
    breaker: CircuitBreaker | None = None,
    *,
    poll_interval: float = 0.5,
) -> None:
    r = _redis_client()
    breaker = breaker or build_circuit_breaker()
    ensure_consumer_group(r)
    while True:
        try:
            count = consume_once(r, provider=provider, breaker=breaker)
            if count == 0:
                time.sleep(poll_interval)
        except Exception as exc:
            logger.exception("Consumer loop error: %s", exc)
            time.sleep(poll_interval)