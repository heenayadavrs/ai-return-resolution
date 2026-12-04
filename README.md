# Resolve — AI Return Resolution Engine

Decision-support workbench for e-commerce returns. Each case is routed from the **customer reason**, the **catalog match**, **visible-damage evidence**, and **policy rules**. A catalog mismatch is evidence. It is not automatic proof of customer fraud.

| Verdict | What it means |
|---------|----------------|
| **Auto-approved** | Reason and evidence align. The case stays out of the default review queue. |
| **Seller-fault** | Evidence supports a seller error: a wrong item, or a matching item with visible damage. |
| **Needs review** | The case is ambiguous, outside policy, or the image cannot be scored. A person should inspect it. |
| **Fraud review** | A suspicious pattern is routed to a human investigator. This is never an automatic rejection. |

`seller_fault` and `fraud_review` are different states with different consequences.

![Customer return approved after reason and evidence aligned](demo/return-approved.png)

---

## Table of contents

1. [Walkthrough](#walkthrough)
2. [Architecture](#architecture)
3. [Decision engine](#decision-engine)
4. [Stack](#stack)
5. [Repository layout](#repository-layout)
6. [Quick start](#quick-start)
7. [API](#api)
8. [Testing](#testing)
9. [Latency](#latency)
10. [Model limitations](#model-limitations)
11. [Licensing](#licensing)

---

## Walkthrough

Screenshots in [`demo/`](demo/) were taken from a local run on 4 December 2026. The demo tenant slug is `demo`.

### Sign in

![Tenant sign-in](demo/login.png)

| Role | Email | Password | Lands on |
|------|-------|----------|----------|
| Admin | `admin@demo.example.com` | `demo-admin-pass` | `/dashboard` |
| Reviewer | `reviewer@demo.example.com` | `demo-reviewer-pass` | `/ops` |
| Customer | `customer@demo.example.com` | `demo-customer-pass` | `/return` |

The API enforces permissions. The shell only hides controls the role cannot use.

### Customer return

![Evaluate a return](demo/return.png)

A customer submits an order, a reason, policy eligibility, and a photo. `python scripts/seed_platform.py` prints the demo `order_id` and `product_id`. Put that product id in `frontend/.env.local` as `NEXT_PUBLIC_DEMO_PRODUCT_ID`, and paste the order id into the form.

A matching photo with reason **Doesn't fit** was scored by the local worker and moved to **Approved**.

![Approved return status](demo/return-approved.png)

Approved cases stay out of the default review queue.

### Review queue

![Case queue filtered to the review queue](demo/cases.png)

Reviewers work a scannable queue. **Review queue only** hides auto-approved cases. Open a ticket to compare evidence, read neutral fraud hints, and override with a required explanation.

![Approved case with evidence and fraud hints that are not treated as proof](demo/case-detail.png)

Fraud hints are signals for a person. They do not change the outcome by themselves, and they are not a finding of customer fraud.

### Admin

![Dashboard of cases by status](demo/dashboard.png)

The dashboard counts recent cases by status. In this run: one approved, one pending review, one submitted.

![Published default return policy](demo/policies.png)

![Demo tenant memberships](demo/users.png)

![Audit viewer](demo/audit.png)

Policies are versioned and published. Membership roles are admin, reviewer, and customer. The audit viewer lists tenant events such as `auth.login`.

---

## Architecture

One FastAPI service and one analysis worker. Redis Streams carry the analysis queue. Uploads use the local filesystem in the default dev setup. PostgreSQL stores cases, decisions, and audit rows under row-level security.

```
┌──────────────────────────────────────────────────────────────┐
│  Next.js                                                     │
│  /return   customer submission and status                    │
│  /ops      review queue and case detail                      │
│  /dashboard  /admin/policies  /admin/users  /audit           │
└────────────────────────────┬─────────────────────────────────┘
                             │ HTTP JSON + JWT
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  FastAPI                                                     │
│  1. Auth + tenant RLS                                        │
│  2. Persist the return and an outbox event                   │
│  3. Worker scores the photo (fake vision or local CLIP)      │
│  4. Pure decide() → verdict + rule_id + explanation          │
└────────────┬──────────────────────────────┬──────────────────┘
             │                              │
             ▼                              ▼
     PostgreSQL 16 + pgvector        Redis Streams
```

The decision function does not touch the network or the database. Vision scoring stays outside the business rules. Thresholds live in configuration. Every non-trivial verdict stores a `rule_id` and an explanation.

---

## Decision engine

`decide()` in `backend/app/decision.py` maps reason × evidence to a route. Scores are signals, not legal findings.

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
| any reason, policy ineligible | — | — | **needs_review** |
| image quality too low to score | — | — | **needs_review** |

Default thresholds in `backend/config/thresholds.yaml`:

- Match ≥ `0.75` counts as a catalog match
- Damage ≥ `0.60` counts as visible damage

With `USE_FAKE_VISION=true`, the worker returns a fixed match of `0.92` and damage of `0.12`. A policy-eligible **Doesn't fit** case then auto-approves. Turn fake vision off to score with the local CLIP checkpoint.

---

## Stack

| Layer | Technology |
|-------|------------|
| Frontend | Next.js 15 App Router, TypeScript, Recharts |
| API | Python, FastAPI |
| Worker | Redis Streams consumer in the same backend package |
| Vision | open_clip `ViT-B-32` / `laion2b_s34b_b79k` locally, or the fake provider |
| Database | PostgreSQL 16 + pgvector |
| Local services | Docker Compose (Postgres, Redis) |

No paid cloud AI APIs.

---

## Repository layout

```
ai-return-resolution/
├── demo/                         # screenshots in this README
├── frontend/                     # Next.js workbench
├── backend/
│   ├── app/
│   │   ├── decision.py           # pure decide()
│   │   ├── scoring.py            # CLIP similarity + damage
│   │   ├── domains/              # auth, returns, policies, audit, AI
│   │   └── worker/               # outbox relay + analysis consumer
│   ├── config/                   # thresholds, damage prompts, policy
│   ├── alembic/                  # schema, RLS, grants
│   └── tests/
├── data/                         # catalog images, evidence fixtures, eval CSVs
├── docs/                         # PRD, architecture, ADRs, latency, demo script
└── docker-compose.yml
```

---

## Quick start

### 1. Postgres and Redis

```bash
docker compose up -d db redis
```

Postgres is published on **localhost:5433**. Redis is on **localhost:6379**.

The `full` profile also builds the API, worker, and Next.js image. The steps below run those processes on the host, which is the setup used for the screenshots.

### 2. Backend

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

pip install -r backend/requirements.txt
cd backend
python scripts/bootstrap_db.py
python scripts/seed_platform.py
```

`seed_platform.py` is safe to run again. It prints the demo `order_id`, `product_id`, and this line:

```text
Set NEXT_PUBLIC_DEMO_PRODUCT_ID=<uuid>
```

Start the API:

```powershell
$env:USE_FAKE_VISION="true"
$env:STORAGE_BACKEND="local"
$env:JWT_SECRET="dev-secret"
$env:REDIS_URL="redis://localhost:6379/0"
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, from `backend/`, with the same variables:

```powershell
python -m app.worker.main
```

`GET http://127.0.0.1:8000/health` returns `{"status":"ok"}` when the API is up.

### 3. Frontend

Create `frontend/.env.local`:

```text
NEXT_PUBLIC_API_BASE=http://localhost:8000
NEXT_PUBLIC_DEMO_PRODUCT_ID=<product id printed by seed_platform.py>
```

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000/login.

On the return form, use the `order_id` printed by the seed script. The external order label is `DEMO-10482`.

### How a scored return moves

1. The customer uploads a photo. Local storage presigns `PUT /v1/uploads/local/...` on the API.
2. `POST /v1/returns` stores the case and an outbox event.
3. The worker scores the image and calls `decide()`.
4. Auto-approved cases become **Approved** and leave the default review queue.
5. Everything else that still needs a person becomes **Pending review**.

---

## API

Authenticated routes expect `Authorization: Bearer <access_token>` from `POST /v1/auth/login`.

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/v1/auth/login` | Tenant login |
| `GET` | `/v1/auth/me` | Current user |
| `POST` | `/v1/uploads/presign` | Start an evidence upload |
| `PUT` | `/v1/uploads/local/{key}` | Store bytes when `STORAGE_BACKEND=local` |
| `POST` | `/v1/returns` | Submit a return |
| `GET` | `/v1/returns` | List cases. `review_queue=true` hides auto-approved work |
| `GET` | `/v1/returns/{id}` | Case detail |
| `POST` | `/v1/returns/{id}/review` | Approve, reject, or override. Override requires a comment, outcome, and explanation |
| `GET` | `/v1/policies` | Policy list |
| `GET` | `/v1/audit/events` | Tenant audit log |
| `GET` | `/health` | API status |

Legacy unauthenticated routes under `/api/returns` still score a single image with the local CLIP functions. The product UI uses `/v1`.

---

## Testing

```bash
cd backend
pytest -q
pytest -m proof -q
```

`tests/test_decision.py` covers the matrix above, including the rule that seller-fault is never encoded as customer fraud. **13 passed** on this machine.

The UI walkthrough exercised:

- Customer login, photo upload, and submit
- Worker analysis to **Approved** for Doesn't fit + a catalog-matching photo
- Review queue hiding that approved case
- Admin dashboard, policy, memberships, audit, and the case detail with reviewer actions

---

## Documentation map

| Doc | Purpose |
|-----|---------|
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | Short demo script |
| [docs/PRD.md](docs/PRD.md) | Product requirements |
| [docs/architecture.md](docs/architecture.md) | Components and compose profiles |
| [docs/erd.md](docs/erd.md) | Core tables |
| [docs/state-diagram.md](docs/state-diagram.md) | Case status versus outcome |
| [docs/latency.md](docs/latency.md) | Measured CLIP latency |
| [docs/adr/](docs/adr/) | Architecture decision records |

---

## Latency

Measured on local CPU with open_clip ViT-B-32, from [docs/latency.md](docs/latency.md):

| Measurement | Time |
|-------------|------|
| Cold model load | **30.14s** |
| Warm scoring mean (n=5) | **0.770s** |
| Warm scoring p50 | **0.387s** |
| Warm scoring p95 | **2.335s** |

Re-run with `python scripts/measure_latency.py` from `backend/`. Numbers are machine-specific. `USE_FAKE_VISION=true` skips the checkpoint, so those requests are much faster and do not measure CLIP.

---

## Model limitations

- Fake vision is a fixed score pair for local development. It does not look at the pixels. Use the OpenCLIP provider when you need a real similarity and damage score.
- Catalog placeholders are geometric stand-ins. Swap real product photos into `data/catalog/images/` before treating similarity as meaningful.
- The evaluation set is small on purpose. The deliverable is the decision pipeline and the stored explanation, not a production accuracy claim.
- Poor lighting, occlusion, odd angles, clutter, and subtle defects should route to **needs review** when image quality is inadequate.
- Raw model confidence is an evidence score, not a legal finding.
- `fraud_review` routes a case to a person. It does not reject the return.
- Seller-fault and fraud-review stay separate.

---

## Licensing

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Model checkpoints and third-party assets are pinned there.
