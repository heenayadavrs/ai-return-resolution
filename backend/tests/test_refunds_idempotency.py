"""Refund idempotency and gateway retry behavior (unit-level)."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.errors import AppError
from app.core.permissions import Role
from app.domains.models import Refund, RefundStatus, ReturnCaseStatus
from app.domains.refunds.gateway import SimulatedGateway
from app.domains.refunds.schemas import RefundCreateRequest
from app.domains.refunds import service as refund_service


class _FakeSession:
    def __init__(self) -> None:
        self.added: list = []
        self._refunds_by_key: dict[str, Refund] = {}
        self._cases: dict = {}
        self.flushed = 0

    def add(self, obj) -> None:
        self.added.append(obj)

    def flush(self) -> None:
        self.flushed += 1
        for obj in self.added:
            if isinstance(obj, Refund) and obj.idempotency_key not in self._refunds_by_key:
                if getattr(obj, "id", None) is None:
                    obj.id = uuid4()
                self._refunds_by_key[obj.idempotency_key] = obj

    def begin_nested(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _approved_case(case_id):
    return SimpleNamespace(
        id=case_id,
        status=ReturnCaseStatus.approved,
        version=1,
        tenant_id=uuid4(),
    )


def _patch_returns(monkeypatch, session):
    monkeypatch.setattr(
        refund_service.returns_repo,
        "require_case",
        lambda _s, cid, **_: session._cases[cid],
    )
    monkeypatch.setattr(
        refund_service.returns_repo,
        "update_case_versioned",
        lambda _s, cid, **kwargs: session._cases[cid],
    )
    monkeypatch.setattr(
        refund_service,
        "_get_refund_by_key",
        lambda _s, tenant_id, idempotency_key: session._refunds_by_key.get(
            idempotency_key
        ),
    )
    monkeypatch.setattr(
        refund_service,
        "audit_service",
        SimpleNamespace(log_refund=lambda *args, **kwargs: None),
    )


def test_sequential_double_submit_returns_same_refund(monkeypatch):
    case_id = uuid4()
    tenant_id = uuid4()
    session = _FakeSession()
    session._cases[case_id] = _approved_case(case_id)

    ctx = SimpleNamespace(
        user_id=uuid4(),
        tenant_id=tenant_id,
        role=Role.admin,
        email="admin@example.com",
        require=lambda _p: None,
    )
    payload = RefundCreateRequest(
        return_case_id=case_id, amount_cents=1200, currency="USD"
    )
    key = "idem-abc"

    _patch_returns(monkeypatch, session)
    gateway = SimulatedGateway()

    first = refund_service.create_refund(
        session, ctx, payload, idempotency_key=key, gateway=gateway
    )
    second = refund_service.create_refund(
        session, ctx, payload, idempotency_key=key, gateway=gateway
    )

    assert first.id == second.id
    assert len(gateway._calls) == 1


def test_gateway_fail_then_retry_succeeds_once(monkeypatch):
    case_id = uuid4()
    tenant_id = uuid4()
    session = _FakeSession()
    session._cases[case_id] = _approved_case(case_id)

    ctx = SimpleNamespace(
        user_id=uuid4(),
        tenant_id=tenant_id,
        role=Role.admin,
        email="admin@example.com",
        require=lambda _p: None,
    )
    payload = RefundCreateRequest(
        return_case_id=case_id, amount_cents=500, currency="usd"
    )

    _patch_returns(monkeypatch, session)
    gateway = SimulatedGateway(fail_next=True)

    failed = refund_service.create_refund(
        session, ctx, payload, idempotency_key="retry-key", gateway=gateway
    )
    assert failed.status == RefundStatus.failed

    succeeded = refund_service.create_refund(
        session, ctx, payload, idempotency_key="retry-key-2", gateway=gateway
    )
    assert succeeded.status == RefundStatus.succeeded
    assert succeeded.gateway_ref
    assert len(gateway._calls) == 2


def test_refund_rejected_when_case_not_approved(monkeypatch):
    case_id = uuid4()
    session = _FakeSession()
    case = _approved_case(case_id)
    case.status = ReturnCaseStatus.pending_review
    session._cases[case_id] = case

    ctx = SimpleNamespace(
        user_id=uuid4(),
        tenant_id=uuid4(),
        role=Role.admin,
        email="admin@example.com",
        require=lambda _p: None,
    )
    _patch_returns(monkeypatch, session)

    with pytest.raises(AppError) as exc:
        refund_service.create_refund(
            session,
            ctx,
            RefundCreateRequest(return_case_id=case_id, amount_cents=100, currency="USD"),
            idempotency_key="k1",
        )
    assert exc.value.code == "invalid_state"