# Resolve — AI Return Resolution Engine

Decision-support workbench for e-commerce returns. Combines **customer reason**, **catalog visual match**, **visible-damage evidence**, and **policy rules** to route each case into one of four outcomes:

| Verdict | Meaning |
|---------|---------|
| **Auto-approved** | Reason + evidence align; safe to approve without ops review |
| **Seller-fault** | Evidence supports seller error (wrong item shipped, or matching item with visible damage) |
| **Needs review** | Ambiguous or policy-edge case; human should inspect |
| **Fraud review** | Suspicious pattern; **human investigation routing only** — never an automatic rejection |

> **Product thesis:** reason + evidence — **not** image mismatch = fraud.

![Resolve analyze workspace — auto-approved resolution](demo/analyze_2.png)

---

## Table of contents

1. [Demo walkthrough](#demo-walkthrough)
2. [Architecture](#architecture)
3. [Decision engine](#decision-engine)
4. [Stack](#stack)
5. [Repository layout](#repository-layout)
6. [Quick start](#quick-start)
7. [How to test each verdict](#how-to-test-each-verdict)
8. [Evaluation dataset](#evaluation-dataset)
9. [API](#api)
10. [Testing](#testing)
11. [Latency](#latency)
12. [Model limitations](#model-limitations)
13. [Licensing](#licensing)

---

## Demo walkthrough

Screenshots live in [`demo/`](demo/).

### 1. Analyze — legitimate return (auto-approved)

![Analyze flow with auto-approved stamp](demo/analyze_2.png)

Customer submits order, product, reason (**Doesn't fit**), and a photo that matches the catalog with no visible damage.

- **Match** high (e.g. `0.81`) + **Damage** low (e.g. `0.02`)
- Verdict stamp: **AUTO-APPROVED**
- Explanation: *Catalog match and no visible damage*
- Auto-approved cases stay **out of the default ops queue**

### 2. Analyze — suspicious mismatch (fraud review)

![Analyze flow with fraud-review stamp](demo/analyze.png)

Same workbench, different evidence: reason claims **Defective / damaged**, but the uploaded photo does not match the ordered catalog SKU.

- **Match** low (e.g. `0.32`) → catalog mismatch
- Verdict stamp: **FRAUD REVIEW**
- This is **routing for human review**, not an automatic deny
- Decision details expose `rule_id` + policy eligibility for audit

### 3. Cases — ops evidence queue

![Ops case queue with seller-fault, needs-review, and fraud-review tickets](demo/cases.png)

Reviewers work a scannable ticket list:

- Filter by **status** (open queue, seller-fault, fraud review, …) and **reason**
- Each ticket shows order, SKU, claimed reason, Match / Damage scores, and a colored verdict badge
- Expand a ticket to compare **catalog reference** vs **submitted evidence**, then override with a **required reviewer reason**

---

## Architecture

One Python package, two processes (`api` + `worker`). Redis Streams for the analysis queue, local or S3-compatible object storage for uploads. No Kafka, Celery, or extra microservices.

```
┌─────────────────────────────────────────────────────────────────┐
│  Frontend (Next.js)                                             │
│  Analyze tab  →  submit reason + image                          │
│  Cases tab    →  evidence queue + reviewer override              │
└────────────────────────────┬────────────────────────────────────┘
                             │ HTTP JSON
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  FastAPI (single service)                                       │
│                                                                 │
│  1. Policy check          → policy_eligible                     │
│  2. Vision scoring        → similarity + damage (open_clip)     │
│  3. Pure decide()         → verdict + rule_id + explanation     │
│  4. Persist + audit       → Postgres                            │
└───────────┬─────────────────────────────┬───────────────────────┘
            │                             │
            ▼                             ▼
   ┌─────────────────┐          ┌─────────────────────┐
   │ PostgreSQL 16   │          │ Local CLIP weights  │
   │ + pgvector      │          │ (no paid cloud AI)  │
   └─────────────────┘          └─────────────────────┘
```

### Request pipeline

```
Customer reason + policy window
              ↓
Catalog image ──┐
                ├── open_clip → similarity_score, damage_score
Return image ───┘
              ↓
     pure decide(reason, scores, policy)
              ↓
  AUTO | SELLER_FAULT | NEEDS_REVIEW | FRAUD_REVIEW
              ↓
     Postgres row + audit event (rule_id + explanation)
```

### Design constraints (enforced in code)

| Rule | Where |
|------|--------|
| Decision engine is a **pure function** (no I/O) | `backend/app/decision.py` |
| Vision isolated from business rules | `backend/app/scoring.py` |
| Thresholds / prompts / policy in config | `backend/config/` |
| Every non-trivial verdict stores `rule_id` + explanation | `ReturnCase` + audit events |
| `seller_fault` ≠ `fraud_review` | decision matrix + tests |

---

## Decision engine

`decide()` maps **reason × evidence** to a route. Scores are signals, not legal truth.

| Reason | Catalog match | Visible damage | Verdict |
|--------|---------------|----------------|---------|
| didn't like / doesn't fit | yes | no | **auto_approved** |
| didn't like / doesn't fit | no | — | **fraud_review** |
| didn't like / doesn't fit | yes | yes | **needs_review** |
| defective | yes | yes | **seller_fault** |
| defective | yes | no | **needs_review** |
| defective | no | — | **fraud_review** |
| wrong item | no | — | **seller_fault** |
| wrong item | yes | — | **needs_review** |
| (any) policy ineligible | — | — | **needs_review** |

Default thresholds (`backend/config/thresholds.yaml`):

- **Match** ≥ `0.75` → catalog match
- **Damage** ≥ `0.60` → visible damage

---

## Stack

| Layer | Technology |
|-------|------------|
| Frontend | Next.js 15 App Router + TypeScript |
| Backend | Python + FastAPI |
| Vision | open_clip `ViT-B-32` / `laion2b_s34b_b79k` (local, CPU) |
| Database | PostgreSQL 16 + pgvector |
| Charts | Recharts |
| Local DB | Docker Compose |

---

## Repository layout

```
ai-return-resolution/
├── demo/                     # UI screenshots used in this README
│   ├── analyze.png           # fraud-review example
│   ├── analyze_2.png         # auto-approved example
│   └── cases.png             # ops queue
├── frontend/                 # Next.js workbench (Analyze + Cases)
├── backend/
│   ├── app/
│   │   ├── decision.py       # pure decide()
│   │   ├── scoring.py        # CLIP similarity + damage
│   │   ├── policy.py         # return window / eligibility
│   │   ├── routers/          # HTTP API
│   │   └── ...
│   ├── config/               # thresholds, damage prompts, policy
│   ├── scripts/              # dataset build, seed, latency
│   └── tests/                # matrix + gold-set tests
├── data/
│   ├── raw/                  # immutable Kaggle CSV
│   ├── catalog/              # products + reference images
│   ├── evidence/             # fixture return photos
│   ├── processed/            # derived return cases
│   └── evaluation/           # expected_cases.csv + labeled_cases.csv
├── docs/                     # PRD, architecture, ADRs, eval/benchmark.md
├── observability/            # Prometheus + Grafana provisioning
├── load/locustfile.py        # optional Locust smoke
└── docker-compose.yml        # profiles: default | full | observability
```

---

## Quick start

### Docker Compose profiles

| Profile | Command | What runs |
|---------|---------|-----------|
| **default** | `docker compose up -d` | Postgres (`:5433`), Redis, MinIO |
| **full** | `docker compose --profile full up -d --build` | + API `:8000`, worker, Next.js `:3000` (`USE_FAKE_VISION=true`) |
| **observability** | `docker compose --profile observability up -d` | Prometheus `:9090`, Grafana `:3001` (scrapes `api:8000/metrics` when API is up) |

Bootstrap inside full stack: `bootstrap_db.py` runs before `uvicorn`. Local-only API uses the same script from `backend/`.

### 1. Postgres (+ Redis / MinIO)

```bash
docker compose up -d
# Postgres mapped to localhost:5433 (avoids clashing with a local Postgres on 5432)
```

### 2. Backend

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r backend/requirements.txt
cd backend
python scripts/bootstrap_db.py               # Alembic + arr_app RLS role
python scripts/seed_platform.py              # demo tenant/users/product/policy
# Optional legacy CLIP fixtures:
# python scripts/build_evaluation_dataset.py
# python scripts/seed_catalog.py
# python scripts/seed_demo_cases.py
$env:USE_FAKE_VISION="true"   # Windows; export USE_FAKE_VISION=true on Unix
$env:STORAGE_BACKEND="local"
uvicorn app.main:app --reload --port 8000
```

In another terminal, start the worker (outbox relay + analysis consumer):

```bash
cd backend
$env:USE_FAKE_VISION="true"
$env:STORAGE_BACKEND="local"
python -m app.worker.main
```

If port **8000** is already used by another app, run on **8001** and point the frontend at it:

```bash
# backend
uvicorn app.main:app --reload --port 8001

# frontend/.env.local
NEXT_PUBLIC_API_BASE=http://localhost:8001
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 (or the port Next.js prints). Use the **Analyze** and **Cases** tabs in the shell.

### Auth (v1)

Multi-tenant JWT auth protects `/v1/*`. Register creates a tenant + admin user:

After `seed_platform.py`:

| Role | Email | Password | Tenant slug |
|------|-------|----------|-------------|
| admin | `admin@demo.example.com` | `demo-admin-pass` | `demo` |
| reviewer | `reviewer@demo.example.com` | `demo-reviewer-pass` | `demo` |
| customer | `customer@demo.example.com` | `demo-customer-pass` | `demo` |

```bash
curl -X POST http://localhost:8000/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@demo.example.com","password":"demo-admin-pass","tenant_slug":"demo"}'
```

Use `Authorization: Bearer <access_token>` on returns, refunds, policies, and audit routes. Unauthenticated `GET /v1/returns` returns **401**.

Row-level security: the API sets `app.tenant_id` per request; cross-tenant rows are invisible (404).

Set `NEXT_PUBLIC_DEMO_PRODUCT_ID` in `frontend/.env.local` to the product UUID printed by `seed_platform.py`.

**Demo walkthrough with login:** [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)

---

## How to test each verdict

Use **Analyze** with products from the catalog dropdown and photos under `data/evidence/`.

| Want | Product | Reason | Evidence file (examples) |
|------|---------|--------|--------------------------|
| **Auto-approved** | `BAG-331` | Doesn't fit | `BAG-331_match_clean.jpg` |
| **Seller-fault** (damage) | `BAG-331` | Defective / damaged | `BAG-331_match_damaged.jpg` |
| **Seller-fault** (wrong item) | `LAMP-012` | Wrong item received | `KRT-204_mismatch.jpg` |
| **Needs review** | `MUG-045` | Wrong item received | `MUG-045_match_clean.jpg` |
| **Fraud review** | `LAMP-012` | Defective / damaged | photo of a different SKU |

In **Cases**, filter **Status → Seller-fault** to see seeded demos (`ORD-10003`, `ORD-10004`, `ORD-10011`, `ORD-10012`).

---

## Evaluation dataset

The Kaggle synthetic returns CSV is preserved immutably and transformed into a small demo/eval set:

```
data/
├── raw/ecommerce_returns.csv          # Kaggle source — do not modify
├── processed/return_cases.csv         # ~72 returned orders + seeded scores
├── catalog/
│   ├── products.csv                   # 8 catalog products
│   └── images/*.jpg                   # one reference image per product
├── evidence/*.jpg                     # reusable evidence fixtures
└── evaluation/expected_cases.csv      # gold decision-matrix cases
```

Regenerate (never touches the raw CSV):

```bash
cd backend
python scripts/build_evaluation_dataset.py
```

| Config | Path |
|--------|------|
| Match / damage thresholds | `backend/config/thresholds.yaml` |
| Damage text prompts | `backend/config/damage_prompts.yaml` |
| Return policy (e.g. 30-day window) | `backend/config/return_policy.json` |

Vision scores in `return_cases.csv` are **seeded evaluation fixtures** for deterministic demos — not outputs of a trained fraud classifier.

| Scenario family | Gold cases |
|-----------------|------------|
| Didn't like / doesn't fit | G01–G02 |
| Wrong item received | G03–G04 |
| Defective / damaged | G05–G06 |
| Wrong-item claim but catalog matches | G07 |
| Defective claim, no visible damage | G08 |
| Contradictory / suspicious | G09–G12 |

### Acceptance matrix

| Case | Reason | Evidence | Expected |
|------|--------|----------|----------|
| T01 | not_liked | match + clean | auto_approved |
| T02 | doesnt_fit | match + clean | auto_approved |
| T03 | defective | match + damaged | seller_fault |
| T04 | wrong_item | mismatch | seller_fault |
| T05 | wrong_item | catalog match | needs_review |
| T06 | defective | match + no visible damage | needs_review |
| T07 | not_liked | different product | fraud_review |
| T08 | doesnt_fit | different product | fraud_review |
| T09 | not_liked | match + damaged | needs_review |
| T10 | defective | different product | fraud_review |

---

## API

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/returns` | Submit return + base64 image |
| `GET` | `/api/returns?verdict=` | Ops queue (excludes `auto_approved` by default) |
| `GET` | `/api/returns/{id}` | Single case |
| `POST` | `/api/returns/{id}/review` | Override with **mandatory** reason |
| `GET` | `/api/catalog` | Catalog products |
| `GET` | `/api/dashboard` | Aggregate stats |
| `GET` | `/health` | API + DB + model status |

---

## Testing

```bash
cd backend
pytest -q                 # unit + matrix (no full stack required)
pytest -m proof -q        # tenant isolation, refund idempotency, AI outage proofs
pytest -m integration -q  # skips automatically if Postgres/migrations unavailable
```

- Every rule change gets a unit test
- Gold set in `expected_cases.csv` drives `decide()` tests with mocked scores
- Seller-fault cases are asserted to **never** be encoded as customer fraud
- `USE_FAKE_VISION=true` in `tests/conftest.py` by default for CI-friendly runs

### Evaluation benchmark

```bash
cd backend
python scripts/expand_labeled_cases.py    # ~100 jittered rows from gold matrix
python scripts/run_eval_benchmark.py      # writes docs/eval/benchmark.md
```

### Load / e2e stubs

- Locust smoke: `load/locustfile.py` (health, login, list returns)
- Playwright outline: `frontend/e2e/smoke.spec.ts` — set `PLAYWRIGHT_BASE_URL`, then `npm run test:e2e` (requires optional `@playwright/test`)

## Documentation map

| Doc | Purpose |
|-----|---------|
| [docs/PRD.md](docs/PRD.md) | Phased product requirements |
| [docs/architecture.md](docs/architecture.md) | Components + compose profiles |
| [docs/erd.md](docs/erd.md) | Core tables (RLS) |
| [docs/state-diagram.md](docs/state-diagram.md) | Case status vs outcome |
| [docs/tradeoffs.md](docs/tradeoffs.md) | MVP choices |
| [docs/adr/](docs/adr/) | Architecture decision records |
| [docs/eval/benchmark.md](docs/eval/benchmark.md) | Generated eval report |

---

## Latency

Measured on local CPU (open_clip ViT-B-32). Latest numbers: [docs/latency.md](docs/latency.md).

Re-run:

```bash
cd backend
python scripts/measure_latency.py
```

Cold CLIP load on CPU is several seconds; warm per-request scoring is typically under a few seconds on CPU-only hardware.

---

## Model limitations

- Catalog/evidence placeholders from `build_evaluation_dataset.py` are geometric stand-ins. Swap real product photos into `data/catalog/images/` and re-run `seed_catalog.py` for meaningful similarity.
- The eval set is intentionally small (~72 rows, 8 products, ~18 evidence fixtures). Scale is not the MVP deliverable — the decision pipeline and explainability are.
- Seeded CSV scores are fixtures for deterministic evaluation, **not** trained-model labels. Do not train a custom fraud classifier on this data.
- Vision fails on poor lighting, occlusion, unusual angles, clutter, and subtle defects. Inadequate image quality should route to **needs_review**.
- Seeded cases demonstrate system behavior — **not** production fraud prevalence or accuracy.
- Raw model confidence is an **evidence score**, not legal truth.
- `fraud_review` = human investigation routing, **never** automatic rejection.
- Seller-fault and fraud-review are deliberately separate states with different consequences.

---

## Licensing

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Local-first MVP: **no paid cloud AI APIs**. Model checkpoints and third-party assets are pinned with licenses documented there.
