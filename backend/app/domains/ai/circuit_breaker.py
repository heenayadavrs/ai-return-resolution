"""Circuit breaker for vision provider calls."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, TypeVar

T = TypeVar("T")


class CircuitState(str, Enum):
    closed = "closed"
    open = "open"
    half_open = "half_open"


class CircuitBreakerOpen(Exception):
    """Raised when the breaker is open and calls are not permitted."""


@dataclass
class CircuitBreaker:
    failure_threshold: int = 5
    recovery_timeout: float = 30.0
    state: CircuitState = field(default=CircuitState.closed, init=False)
    failure_count: int = field(default=0, init=False)
    last_failure_time: float | None = field(default=None, init=False)

    @property
    def is_open(self) -> bool:
        if self.state == CircuitState.open:
            if self._recovery_elapsed():
                self.state = CircuitState.half_open
                return False
            return True
        return False

    def _recovery_elapsed(self) -> bool:
        if self.last_failure_time is None:
            return True
        return (time.monotonic() - self.last_failure_time) >= self.recovery_timeout

    def record_success(self) -> None:
        self.failure_count = 0
        self.state = CircuitState.closed
        self.last_failure_time = None

    def record_failure(self) -> None:
        self.failure_count += 1
        self.last_failure_time = time.monotonic()
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.open

    def call(self, fn: Callable[[], T]) -> T:
        if self.is_open:
            raise CircuitBreakerOpen("vision circuit breaker is open")
        try:
            result = fn()
        except Exception:
            self.record_failure()
            raise
        self.record_success()
        return result