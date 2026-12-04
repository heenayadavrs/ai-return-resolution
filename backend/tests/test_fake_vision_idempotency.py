"""Idempotent AI analysis with FakeVisionProvider (no Redis)."""

from __future__ import annotations

import time
import uuid
from unittest.mock import MagicMock, patch

import pytest

from app.domains.ai.circuit_breaker import CircuitBreaker, CircuitState
from app.domains.ai.provider import FakeVisionProvider
from app.domains.ai.service import get_existing_analysis, run_analysis_for_case
from app.domains.models import AIAnalysis, ReturnCaseStatus


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


@pytest.fixture
def tenant_id():
    return uuid.uuid4()


@pytest.fixture
def case_id():
    return uuid.uuid4()


def test_get_existing_analysis_key(tenant_id, case_id):
    session = MagicMock()
    existing = AIAnalysis(
        tenant_id=tenant_id,
        return_case_id=case_id,
        idempotency_key=f"analyze:{case_id}",
        model_name="fake",
        prompt_version="1",
    )
    session.execute.return_value = _ScalarResult(existing)
    assert get_existing_analysis(session, tenant_id, case_id) is existing


def test_run_analysis_returns_existing_without_provider_call(tenant_id, case_id):
    session = MagicMock()
    existing = AIAnalysis(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        return_case_id=case_id,
        idempotency_key=f"analyze:{case_id}",
        model_name="fake",
        prompt_version="1",
    )
    session.execute.return_value = _ScalarResult(existing)
    provider = FakeVisionProvider()
    provider.analyze = MagicMock(side_effect=AssertionError("should not analyze"))  # type: ignore[method-assign]
    breaker = CircuitBreaker()

    result = run_analysis_for_case(session, case_id, tenant_id, provider, breaker)
    assert result is existing
    provider.analyze.assert_not_called()


def test_run_analysis_delegates_to_unavailable_when_breaker_open(tenant_id, case_id):
    session = MagicMock()
    session.execute.return_value = _ScalarResult(None)
    stub = AIAnalysis(
        tenant_id=tenant_id,
        return_case_id=case_id,
        idempotency_key=f"analyze:{case_id}",
        model_name="unavailable",
        prompt_version="n/a",
    )
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=3600.0)
    breaker.state = CircuitState.open
    breaker.failure_count = 1
    breaker.last_failure_time = time.monotonic()
    provider = FakeVisionProvider()

    case = MagicMock()
    case.tenant_id = tenant_id
    case.status = ReturnCaseStatus.analyzing
    case.version = 1

    with (
        patch("app.domains.ai.service.repo.require_case", return_value=case),
        patch(
            "app.domains.ai.service._handle_analysis_unavailable",
            return_value=stub,
        ) as unavailable,
    ):
        result = run_analysis_for_case(session, case_id, tenant_id, provider, breaker)
    unavailable.assert_called_once()
    assert result is stub