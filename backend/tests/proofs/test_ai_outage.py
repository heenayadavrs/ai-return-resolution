"""AI outage proof: circuit open / failures route to human review without losing case."""

from __future__ import annotations

import time
import uuid
from unittest.mock import MagicMock, patch

import pytest

from app.domains.ai.circuit_breaker import CircuitBreaker, CircuitState
from app.domains.ai.provider import FakeVisionProvider
from app.domains.ai.service import _handle_analysis_unavailable, run_analysis_for_case
from app.domains.models import AIAnalysis, DecisionOutcome, ReturnCaseStatus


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


@pytest.mark.proof
def test_circuit_open_routes_pending_review_with_analysis_unavailable(tenant_id, case_id):
    session = MagicMock()
    session.execute.return_value = _ScalarResult(None)

    case = MagicMock()
    case.id = case_id
    case.tenant_id = tenant_id
    case.status = ReturnCaseStatus.analyzing
    case.version = 2
    case.analysis_unavailable = False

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
    provider = FakeVisionProvider(raise_on_analyze=True)

    captured: dict = {}

    def _track_unavailable(sess, c, tid):
        captured["case"] = c
        return stub

    with (
        patch("app.domains.ai.service.repo.require_case", return_value=case),
        patch("app.domains.ai.service._handle_analysis_unavailable", side_effect=_track_unavailable),
    ):
        result = run_analysis_for_case(session, case_id, tenant_id, provider, breaker)

    assert result is stub
    assert captured["case"] is case


@pytest.mark.proof
def test_handle_analysis_unavailable_sets_pending_review_and_stub_decision(tenant_id, case_id):
    case = MagicMock()
    case.id = case_id
    case.tenant_id = tenant_id
    case.status = ReturnCaseStatus.analyzing
    case.version = 1
    case.analysis_unavailable = False

    session = MagicMock()
    decisions: list = []
    analyses: list = []

    def _capture_add(obj):
        from app.domains.models import Decision

        if isinstance(obj, Decision):
            decisions.append(obj)
        elif isinstance(obj, AIAnalysis):
            analyses.append(obj)

    session.add.side_effect = _capture_add

    updated_values: dict = {}

    def _fake_update(_session, _cid, *, version, values):
        updated_values.update(values)
        case.status = values.get("status", case.status)
        case.analysis_unavailable = values.get(
            "analysis_unavailable", case.analysis_unavailable
        )
        case.version = version + 1
        return case

    with (
        patch("app.domains.ai.service.repo.update_case_versioned", side_effect=_fake_update),
        patch("app.domains.ai.service.repo.add_case_event"),
        patch("app.domains.ai.service.apply_transition") as apply_transition,
    ):
        apply_transition.side_effect = lambda _from, to, *_a, **_k: setattr(case, "status", to)
        stub = _handle_analysis_unavailable(session, case, tenant_id)

    assert stub.model_name == "unavailable"
    assert updated_values["status"] == ReturnCaseStatus.pending_review
    assert updated_values["analysis_unavailable"] is True
    assert len(decisions) == 1
    assert decisions[0].outcome == DecisionOutcome.needs_review
    assert decisions[0].rule_ids == ["analysis_unavailable"]
    assert case.id == case_id


@pytest.mark.proof
def test_fake_provider_forced_failure_when_breaker_open_does_not_destroy_case(tenant_id, case_id):
    session = MagicMock()
    session.execute.return_value = _ScalarResult(None)

    case = MagicMock()
    case.id = case_id
    case.tenant_id = tenant_id
    case.status = ReturnCaseStatus.analyzing
    case.version = 1

    provider = FakeVisionProvider(simulate_circuit_open=True)
    breaker = CircuitBreaker()

    with (
        patch("app.domains.ai.service.repo.require_case", return_value=case),
        patch(
            "app.domains.ai.service._handle_analysis_unavailable",
            return_value=AIAnalysis(
                tenant_id=tenant_id,
                return_case_id=case_id,
                idempotency_key=f"analyze:{case_id}",
                model_name="unavailable",
                prompt_version="n/a",
            ),
        ) as unavailable,
        patch("app.domains.ai.service._reference_embedding") as ref_emb,
    ):
        ref_emb.side_effect = AssertionError("should not reach embedding on open breaker")
        breaker.state = CircuitState.open
        breaker.failure_count = 5
        breaker.last_failure_time = time.monotonic()
        run_analysis_for_case(session, case_id, tenant_id, provider, breaker)

    unavailable.assert_called_once()
    assert unavailable.call_args[0][1].id == case_id