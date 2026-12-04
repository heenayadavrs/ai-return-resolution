# Product requirements — AI Return Resolution Engine

## Vision

Decision-support for e-commerce returns: combine **customer reason**, **visual evidence**, **policy eligibility**, and **auditability**. Image mismatch alone is never automatic proof of customer fraud.

## Users

| Persona | Goal |
|---------|------|
| Customer | Submit a return with photos and track status |
| Reviewer | Triage ambiguous, seller-fault, and fraud-review cases |
| Admin | Configure policies, users, refunds, and tenant settings |

## Phases

### Phase 1 — MVP workbench (shipped)

- Legacy `/api` analyze + ops queue for demos
- Pure `decide()` matrix with `rule_id` + explanation on every non-trivial verdict
- Local open_clip vision (no paid cloud AI)
- Postgres persistence for cases and audit

### Phase 2 — Multi-tenant platform (current)

- JWT auth, roles, permissions, RLS via `app.tenant_id`
- v1 REST: returns lifecycle, policies, refunds (idempotent), fraud signals, audit
- Async analysis worker (Redis stream) with circuit breaker and `analysis_unavailable` routing
- Simulated refund gateway; single successful refund per idempotency key

### Phase 3 — Hardening & scale-out (next)

- Proof tests (tenant isolation, refund idempotency, AI outage)
- Evaluation benchmark harness + labeled regression set
- Observability profile (Prometheus + Grafana)
- Load / e2e smoke stubs

## Non-negotiable product rules

1. `seller_fault` and `fraud_review` are distinct outcomes with different ops consequences.
2. `fraud_review` routes to human investigation — never auto-reject.
3. `auto_approved` cases stay out of the default ops queue.
4. Reviewer overrides require a reason.
5. Inadequate image quality → human review (`needs_review`), not silent approval.

## Success metrics (MVP)

- Six gold matrix scenarios pass in CI
- Legitimate aligned case auto-approves
- Seller-fault never encoded as customer fraud
- Reviewer can inspect evidence and override
- README documents model limits and measured latency