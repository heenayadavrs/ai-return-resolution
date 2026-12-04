# ADR 0002: Redis streams for async analysis (not Celery)

## Status

Accepted

## Context

Return analysis is async but MVP scope is a single backend + one worker process. Introducing Celery/Kafka adds operational surface.

## Decision

- Publish `return.submitted` events to a transactional outbox.
- Relay outbox rows to a **Redis stream** (`arr:analysis`).
- Worker consumer calls `run_analysis_for_case` with idempotency on `AIAnalysis`.

## Consequences

- Redis is required for full stack (`docker compose` default profile).
- Worker shares vision and DB code paths with API; circuit breaker protects both.
- Horizontal scaling later = more consumer instances in the same group.