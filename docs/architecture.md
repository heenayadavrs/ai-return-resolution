# Architecture

One backend service for MVP. Vision and decision logic stay isolated; the decision engine remains a pure function.

## Component diagram

```mermaid
flowchart TB
  subgraph clients [Clients]
    WEB[Next.js web]
    OPS[Ops workbench]
  end

  subgraph api [FastAPI arr-api]
    AUTH[Auth / JWT]
    RET[Returns v1]
    POL[Policies]
    REF[Refunds]
    FRA[Fraud signals]
    AUD[Audit]
    MET["/metrics"]
  end

  subgraph worker [Worker]
    CON[Redis consumer]
    VIS[Vision provider]
    CB[Circuit breaker]
  end

  subgraph data [Data plane]
    PG[(PostgreSQL + pgvector RLS)]
    RD[(Redis streams)]
    S3[(MinIO evidence)]
  end

  WEB --> AUTH
  OPS --> RET
  RET --> PG
  REF --> PG
  CON --> RD
  CON --> VIS
  CON --> CB
  VIS --> S3
  CON --> PG
  MET --> PROM[Prometheus]
```

## Request paths

| Path | Auth | Notes |
|------|------|-------|
| `/v1/auth/*` | Register/login owner DB | Creates tenant + admin |
| `/v1/returns/*` | Bearer + permission | RLS set per request |
| `/api/*` | Legacy demo | Compatibility during upgrade |
| `/health`, `/ready` | Public | Orchestration probes |

## Decision flow (worker)

```
return.submitted → outbox → Redis stream
    → run_analysis_for_case
        → vision scores → calibrate → decide() / evaluator
        → persist Decision + transition case status
```

If vision is unavailable (circuit open): case moves to `pending_review` with `analysis_unavailable` and rule `analysis_unavailable` — case row is preserved.

## Deployment profiles (Docker Compose)

| Profile | Services |
|---------|----------|
| _(default)_ | `db`, `redis`, `minio` |
| `full` | + `api`, `worker`, `web` |
| `observability` | + `prometheus`, `grafana` |

See root [README.md](../README.md) for commands.