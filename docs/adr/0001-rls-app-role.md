# ADR 0001: Row-level security via `arr_app` and `app.tenant_id`

## Status

Accepted

## Context

Multi-tenant SaaS requires defense in depth: application code must not be the only guard against cross-tenant reads.

## Decision

- Migrations run as DB owner; application traffic uses role `arr_app`.
- Every tenant-scoped table enables **FORCE ROW LEVEL SECURITY** with policy  
  `tenant_id::text = current_setting('app.tenant_id', true)`.
- FastAPI dependency `get_auth_context` sets `SET LOCAL app.tenant_id` before queries.

## Consequences

- Integration tests must set tenant context on sessions.
- Bootstrap and auth registration use owner sessions for tenant/user creation.
- Cross-tenant access returns **404** (no row), not 403, to avoid leaking IDs.