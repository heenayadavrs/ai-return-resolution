"""Single-refund semantics under concurrent idempotent submits (proof)."""

from __future__ import annotations

import threading
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.permissions import Role
from app.domains.models import Refund, RefundStatus, ReturnCaseStatus
from app.domains.refunds.gateway import SimulatedGateway
from app.domains.refunds.schemas import RefundCreateRequest
from app.domains.refunds import service as refund_service


class _ThreadSafeFakeSession:
    """Minimal session with nested savepoint + keyed refund store."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.added: list = []
        self._refunds_by_key: dict[str, Refund] = {}
        self._cases: dict = {}

    def add(self, obj) -> None:
        with self._lock:
            self.added.append(obj)

    def flush(self) -> None:
        with self._lock:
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


def _patch_refund_deps(monkeypatch, session: _ThreadSafeFakeSession):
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


@pytest.mark.proof
def test_sequential_double_submit_single_gateway_call(monkeypatch):
    case_id = uuid4()
    tenant_id = uuid4()
    session = _ThreadSafeFakeSession()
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
    key = "idem-proof-sequential"

    _patch_refund_deps(monkeypatch, session)
    gateway = SimulatedGateway()

    first = refund_service.create_refund(
        session, ctx, payload, idempotency_key=key, gateway=gateway
    )
    second = refund_service.create_refund(
        session, ctx, payload, idempotency_key=key, gateway=gateway
    )

    assert first.id == second.id
    assert first.status == RefundStatus.succeeded
    assert len(gateway._calls) == 1


@pytest.mark.proof
def test_threaded_idempotent_submit_single_success(monkeypatch):
    case_id = uuid4()
    tenant_id = uuid4()
    session = _ThreadSafeFakeSession()
    session._cases[case_id] = _approved_case(case_id)

    ctx = SimpleNamespace(
        user_id=uuid4(),
        tenant_id=tenant_id,
        role=Role.admin,
        email="admin@example.com",
        require=lambda _p: None,
    )
    payload = RefundCreateRequest(
        return_case_id=case_id, amount_cents=990, currency="USD"
    )
    key = "idem-proof-parallel"

    _patch_refund_deps(monkeypatch, session)
    gateway = SimulatedGateway()

    results: list = []
    errors: list[BaseException] = []

    def _worker():
        try:
            results.append(
                refund_service.create_refund(
                    session, ctx, payload, idempotency_key=key, gateway=gateway
                )
            )
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert len(results) == 8
    refund_ids = {r.id for r in results}
    assert len(refund_ids) == 1
    assert all(r.status == RefundStatus.succeeded for r in results)
    assert len(gateway._calls) == 1