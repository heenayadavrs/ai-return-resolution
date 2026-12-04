"""Circuit breaker unit tests."""

from __future__ import annotations

import time

import pytest

from app.domains.ai.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpen,
    CircuitState,
)


def test_closed_allows_calls_and_resets_failures():
    breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=1.0)
    assert breaker.call(lambda: 42) == 42
    assert breaker.state == CircuitState.closed
    assert breaker.failure_count == 0


def test_opens_after_threshold():
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=30.0)

    def boom() -> None:
        raise RuntimeError("fail")

    with pytest.raises(RuntimeError):
        breaker.call(boom)
    assert breaker.state == CircuitState.closed
    with pytest.raises(RuntimeError):
        breaker.call(boom)
    assert breaker.state == CircuitState.open
    with pytest.raises(CircuitBreakerOpen):
        breaker.call(lambda: "nope")


def test_half_open_recovers_after_timeout():
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=0.05)
    with pytest.raises(RuntimeError):
        breaker.call(lambda: (_ for _ in ()).throw(RuntimeError("x")))
    assert breaker.is_open is True
    time.sleep(0.06)
    assert breaker.is_open is False
    assert breaker.call(lambda: "ok") == "ok"
    assert breaker.state == CircuitState.closed