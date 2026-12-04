# ADR 0003: Dual lifecycle — case status vs decision outcome

## Status

Accepted

## Context

Ops needs workflow states (submitted, analyzing, approved, refunded) distinct from routing labels (auto_approved, fraud_review, seller_fault).

## Decision

- `ReturnCase.status` follows a finite state machine in `transitions.py`.
- Each analysis or review produces a `Decision` row with `outcome`, `rule_ids`, and `input_snapshot` for replay.
- AI outage sets `analysis_unavailable=true` and outcome `needs_review` with rule `analysis_unavailable`.

## Consequences

- Dashboards can aggregate by outcome while queues filter by status.
- `replay_decision_from_snapshot` verifies evaluator parity in tests.
- Reviewer overrides append human decisions without deleting AI evidence.