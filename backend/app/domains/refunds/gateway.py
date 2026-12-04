"""Simulated payment gateway for refund processing."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4


@dataclass
class GatewayResult:
    success: bool
    gateway_ref: str | None = None
    error_message: str | None = None


@dataclass
class SimulatedGateway:
    """In-memory gateway with injectable failures for tests."""

    fail_next: bool = False
    fail_count: int = 0
    _calls: list[dict] = field(default_factory=list)

    def process_refund(
        self,
        *,
        amount_cents: int,
        currency: str,
        idempotency_key: str,
    ) -> GatewayResult:
        self._calls.append(
            {
                "amount_cents": amount_cents,
                "currency": currency,
                "idempotency_key": idempotency_key,
            }
        )
        if self.fail_next or self.fail_count > 0:
            if self.fail_next:
                self.fail_next = False
            else:
                self.fail_count -= 1
            return GatewayResult(
                success=False,
                error_message="Simulated gateway failure",
            )
        return GatewayResult(success=True, gateway_ref=f"sim_{uuid4().hex[:16]}")