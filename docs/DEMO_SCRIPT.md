# Demo script (~5 minutes)

## Prerequisites

```bash
docker compose up -d   # Postgres :5433, Redis, S3Mock

cd backend
# Windows PowerShell:
$env:USE_FAKE_VISION="true"
$env:STORAGE_BACKEND="local"
$env:JWT_SECRET="dev-secret"
python scripts/bootstrap_db.py
python scripts/seed_platform.py
uvicorn app.main:app --reload --port 8000

# another terminal — worker
cd backend
$env:USE_FAKE_VISION="true"
$env:STORAGE_BACKEND="local"
python -m app.worker.main

# frontend
cd frontend
# .env.local already has NEXT_PUBLIC_DEMO_PRODUCT_ID from seed output
npm run dev
```

Or: `docker compose --profile full up -d --build`

## 1. Login (v1)

| Role | Email | Password | Tenant |
|------|-------|----------|--------|
| admin | admin@demo.example.com | demo-admin-pass | demo |
| reviewer | reviewer@demo.example.com | demo-reviewer-pass | demo |
| customer | customer@demo.example.com | demo-customer-pass | demo |

Open http://localhost:3000/login — or:

```bash
curl -X POST http://localhost:8000/v1/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"admin@demo.example.com\",\"password\":\"demo-admin-pass\",\"tenant_slug\":\"demo\"}"
```

Unauthenticated `GET /v1/returns` must return **401**.

## 2. Customer return (authenticated)

1. Login as customer → http://localhost:3000/return
2. Submit a return with an image (v1 upload path when signed in)
3. Open status page for the case id
4. Worker moves `submitted → analyzing → approved|pending_review`

## 3. Legacy analyze (optional, no auth)

1. Open http://localhost:3000/return without login (legacy `/api` banner)
2. Select **BAG-331**, reason **Doesn't fit**, upload `data/evidence/BAG-331_match_clean.jpg` → **AUTO-APPROVED**
3. Defective + damaged image → **SELLER-FAULT**; mismatch → **FRAUD REVIEW** routing

## 4. Ops review

1. Login as reviewer → http://localhost:3000/ops
2. Open a pending case — images, evidence, explanation, history, fraud hints (factual only)
3. Override with a **required** comment
4. Admin → policies / users / audit / dashboard

## 5. Proof checks

```bash
cd backend
pytest -m proof -q
python scripts/run_eval_benchmark.py
```

## Talking points

- Reason + evidence — mismatch is evidence, not automatic customer fraud
- Lifecycle states vs decision outcomes are separate axes
- `fraud_review` = human routing only; Phase-8 signals never change the outcome alone
- Failed AI (circuit open) → `pending_review` with `analysis_unavailable`
- RLS + named permissions; UI hides actions but API enforces them
