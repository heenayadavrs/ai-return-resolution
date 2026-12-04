# Tradeoffs

| Choice | Upside | Downside |
|--------|--------|----------|
| Single FastAPI service | Simple deploy, shared domain logic | Must discipline module boundaries manually |
| FORCE RLS on `arr_app` | Strong tenant isolation | Every session needs `app.tenant_id`; owner role for bootstrap |
| Redis streams vs Celery | Lightweight async for MVP | No built-in task UI; retry semantics are custom |
| Pure `decide()` function | Testable matrix, replayable snapshots | Policy evolution requires versioned evaluator + tests |
| Local CLIP only | No API spend, reproducible demos | CPU latency; weaker on subtle defects |
| Simulated refund gateway | Proof-friendly idempotency tests | Not PSP integration |
| Legacy `/api` + v1 | Gradual frontend migration | Two auth models during transition |
| Jittered labeled eval set (~100 rows) | Regression sensitivity | Not representative of production fraud rates |

## Explicit non-goals (MVP)

- Kafka, microservices, paid cloud LLM/vision APIs
- Training a custom fraud classifier on the Kaggle synthetic CSV
- Automatic rejection on `fraud_review`