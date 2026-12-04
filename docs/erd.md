# Entity relationship (key tables)

```mermaid
erDiagram
  TENANTS ||--o{ MEMBERSHIPS : has
  USERS ||--o{ MEMBERSHIPS : has
  TENANTS ||--o{ CUSTOMERS : has
  TENANTS ||--o{ PRODUCTS : has
  TENANTS ||--o{ ORDERS : has
  CUSTOMERS ||--o{ ORDERS : places
  TENANTS ||--o{ RETURN_CASES : owns
  CUSTOMERS ||--o{ RETURN_CASES : files
  ORDERS ||--o{ RETURN_CASES : references
  RETURN_CASES ||--o{ RETURN_ITEMS : contains
  PRODUCTS ||--o{ RETURN_ITEMS : sku
  RETURN_CASES ||--o{ IMAGES : evidence
  RETURN_CASES ||--o{ AI_ANALYSES : scored_by
  RETURN_CASES ||--o{ DECISIONS : verdicts
  RETURN_CASES ||--o{ CASE_EVENTS : audit
  RETURN_CASES ||--o{ REFUNDS : settlement
  TENANTS ||--o{ POLICIES : configures
  POLICIES ||--o{ POLICY_VERSIONS : versions

  TENANTS {
    uuid id PK
    string slug UK
    jsonb settings
  }

  RETURN_CASES {
    uuid id PK
    uuid tenant_id FK
    enum status
    int version
    bool analysis_unavailable
    text customer_reason
  }

  DECISIONS {
    uuid id PK
    uuid tenant_id FK
    enum outcome
    text[] rule_ids
    jsonb input_snapshot
  }

  REFUNDS {
    uuid id PK
    uuid tenant_id FK
    string idempotency_key UK
    enum status
  }
```

All tenant-scoped tables enforce RLS: `tenant_id::text = current_setting('app.tenant_id', true)`.