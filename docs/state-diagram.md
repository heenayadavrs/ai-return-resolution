# Return case lifecycle

Case **status** (workflow) is separate from decision **outcome** (routing label on each `Decision` row).

## Status state machine

```mermaid
stateDiagram-v2
  [*] --> submitted: customer submits
  submitted --> analyzing: worker picks up
  analyzing --> pending_review: needs human / AI unavailable
  analyzing --> approved: auto_approved outcome
  pending_review --> approved: reviewer approves
  pending_review --> rejected: reviewer rejects
  approved --> refunded: idempotent refund success
  rejected --> [*]
  refunded --> [*]
```

## Outcome labels (decision engine)

| Outcome | Typical next status |
|---------|---------------------|
| `auto_approved` | `approved` |
| `seller_fault` | `pending_review` (ops seller queue) |
| `needs_review` | `pending_review` |
| `fraud_review` | `pending_review` (fraud lane) |

Human overrides create a new `Decision` with `source=human` and required reviewer reason; they do not silently rewrite AI snapshots.