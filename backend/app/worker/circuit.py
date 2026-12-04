"""Worker-local circuit breaker factory."""

from __future__ import annotations

from app.core.settings import get_settings
from app.domains.ai.circuit_breaker import CircuitBreaker, CircuitBreakerOpen

__all__ = ["CircuitBreaker", "CircuitBreakerOpen", "build_circuit_breaker"]


def build_circuit_breaker() -> CircuitBreaker:
    settings = get_settings()
    return CircuitBreaker(
        failure_threshold=settings.circuit_failure_threshold,
        recovery_timeout=settings.circuit_recovery_seconds,
    )