"""Poll outbox_events and publish to Redis Streams."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
import redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import OwnerSessionLocal
from app.core.settings import get_settings
from app.domains.models import OutboxEvent

logger = logging.getLogger(__name__)


def _redis_client() -> redis.Redis:
    settings = get_settings()
    return redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_timeout=30,
        socket_connect_timeout=5,
    )


def fetch_unpublished(session: Session, *, limit: int = 50) -> list[OutboxEvent]:
    stmt = (
        select(OutboxEvent)
        .where(OutboxEvent.published_at.is_(None))
        .order_by(OutboxEvent.created_at.asc())
        .limit(limit)
    )
    return list(session.execute(stmt).scalars().all())


def publish_event(r: redis.Redis, event: OutboxEvent) -> str:
    settings = get_settings()
    fields = {
        "event_id": str(event.id),
        "tenant_id": str(event.tenant_id),
        "aggregate_type": event.aggregate_type,
        "aggregate_id": str(event.aggregate_id),
        "event_type": event.event_type,
        "payload": json.dumps(event.payload),
    }
    return r.xadd(settings.analysis_stream, fields)


def relay_once(*, limit: int = 50) -> int:
    settings = get_settings()
    r = _redis_client()
    published = 0
    with OwnerSessionLocal() as session:
        events = fetch_unpublished(session, limit=limit)
        for event in events:
            try:
                publish_event(r, event)
            except Exception as exc:
                logger.exception("Failed to publish outbox event %s: %s", event.id, exc)
                session.rollback()
                continue
            event.published_at = datetime.now(timezone.utc)
            published += 1
        session.commit()
    if published:
        logger.info("Relayed %d outbox event(s) to %s", published, settings.analysis_stream)
    return published


def relay_loop(*, poll_interval: float = 1.0) -> None:
    import time

    while True:
        try:
            relay_once()
        except Exception as exc:
            logger.exception("Outbox relay iteration failed: %s", exc)
        time.sleep(poll_interval)