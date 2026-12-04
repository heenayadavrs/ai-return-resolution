# v0 Baseline Audit — AI Return Resolution Engine

**Date:** 2026-12-04  
**Commit:** `76170bd` (`main`)  
**Tag:** `v0-baseline`

## Live boot notes

| Check | Result | Notes |
|-------|--------|-------|
| `docker compose up -d` (Postgres/pgvector) | Pass | Container `arr-postgres` healthy on `localhost:5433` |
| `pg_isready` | Pass | Accepting connections as user `arr` |
| API on `:8000` | Not running at audit time | Not started as a long-lived process during audit; prior runs known from README/demo |
| Web on `:3000` | Not running at audit time | Same |
| Full `pytest` suite | Partial | Suite import path pulls `torch`/`open_clip`; decision/policy unit tests are the reliable fast path. Dataset tests need built artifacts under `data/`. |
| Static inventory | Complete | See below |

## What works

- Pure `decide()` matrix (`backend/app/decision.py`) with T01–T10 coverage and seller-fault ≠ fraud assertions.
- Local open_clip scoring (`backend/app/scoring.py`): 512-d pgvector catalog match + zero-shot damage prompts. No paid cloud AI.
- FastAPI routes under `/api`: create/list/get returns, reviewer override (reason required), catalog, dashboard, seller-signals, `/health`.
- Default ops queue excludes `auto_approved`.
- Next.js 15.5 UI: `/` shell with Analyze/Cases tabs; `/return` and `/ops` standalone routes; verdict stamp; evidence tickets.
- Docker Compose Postgres 16 + pgvector; full compose adds backend + frontend only.
- Eval fixtures under `data/` and gold cases G01–G12; latency numbers in `docs/latency.md`.

## What is broken or unfinished

- Live API always passes `policy_eligible=True` (no order date). `return_policy.json` unused by API.
- `min_image_quality_similarity` never read; poor images not routed to review.
- Review accepts any verdict; no transition table, no optimistic locking.
- No auth, tenants, RLS, refunds, queue/worker, Redis, MinIO, rate limits, request IDs, error envelope, Alembic, CI, or pre-commit.
- Schema via `create_all`; audit table is mutable.
- Images stored as base64 → local disk; CLIP runs in the HTTP request path (cold load ~30s CPU).
- `GET /api/dashboard` and Recharts unused; ops has no initial loading UI; health `degraded` treated as offline in the shell.
- Seller-signals endpoint unused in UI.

## Folder / route / table / AI inventory

### Folders

```
ai-return-resolution/
├── backend/app/          FastAPI app (flat package)
├── backend/config/       thresholds, damage prompts, return_policy.json
├── backend/scripts/      dataset, seed, latency
├── backend/tests/        decision, policy, api health, dataset
├── frontend/app/         /, /return, /ops
├── data/                 raw, catalog, evidence, processed, evaluation
├── docker/               Dockerfiles + full compose
├── docs/                 DEMO_SCRIPT, latency
└── docker-compose.yml    Postgres only
```

### HTTP routes

| Method | Path | Status |
|--------|------|--------|
| GET | `/health` | Works |
| POST | `/api/returns` | Works (sync CLIP) |
| GET | `/api/returns` | Works |
| GET | `/api/returns/{id}` | Works |
| POST | `/api/returns/{id}/review` | Works (no transition guards) |
| GET | `/api/catalog` | Works |
| GET | `/api/dashboard` | Works, unused by UI |
| GET | `/api/seller-signals` | Works, unused by UI |
| GET | `/files/catalog/*`, `/files/evidence/*` | Works |

### DB tables

| Table | Columns (summary) |
|-------|-------------------|
| `catalog_items` | sku PK, name, category, reference_image_path, reference_embedding Vector(512) |
| `returns` | id, order_id, sku FK, customer_reason, image_path, policy_eligible, similarity/damage scores, verdict, rule_id, explanation, reviewer_*, created_at |
| `audit_events` | id, return_id FK, event_type, payload JSONB, created_at |

No Alembic. No `tenant_id`. No RLS.

### AI calls

| Call | Where | Provider |
|------|-------|----------|
| Image embed | `scoring.embed_image` | open_clip ViT-B-32 / laion2b_s34b_b79k |
| Catalog match | `scoring.catalog_match_score` | cosine vs pgvector embedding |
| Damage likelihood | `scoring.damage_likelihood` | zero-shot text prompts from YAML |

## Module disposition

| Module | Mark | Reason |
|--------|------|--------|
| `decision.py` + tests | **Keep** | Pure matrix is the product core |
| `scoring.py` CLIP behavior | **Keep** (move behind VisionProvider) | Local-first vision |
| `config/thresholds.yaml`, `damage_prompts.yaml` | **Keep** | Versioned config |
| Verdict stamp + ops tickets UI | **Keep** (extend) | Distinct product UX |
| `data/` gold set, latency doc | **Keep** | Eval baseline |
| `models.py`, `routers/returns.py`, `policy.py`, `schemas.py`, `config.py` | **Refactor** | Need domains, tenants, real policy window |
| `audit_events` | **Refactor** → append-only `case_events` | Compliance |
| Frontend pages | **Refactor** | Auth, more routes, states |
| Compose | **Refactor** | Add api, worker, redis, minio |
| Auth / RLS / worker / outbox / MinIO / refunds / fraud / CI / OTel | **Rewrite** | Absent today |

## Branching

- Tag: `v0-baseline` at `76170bd`
- Working branch: `upgrade/platform`
