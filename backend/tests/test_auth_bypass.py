"""Unauthenticated access to v1 routes must fail closed."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.permissions import Permission, Role, has_permission
from app.main import app


def test_v1_returns_list_requires_authentication():
    with TestClient(app) as client:
        res = client.get("/v1/returns")
    assert res.status_code == 401
    body = res.json()
    assert body["error"]["code"] == "unauthorized"


def test_v1_returns_submit_requires_authentication():
    with TestClient(app) as client:
        res = client.post("/v1/returns", json={})
    assert res.status_code == 401


def test_permission_helper_rejects_missing_permission():
    assert has_permission(Role.customer, Permission.refunds_create) is False
    assert has_permission(Role.reviewer, Permission.returns_override) is True


@pytest.mark.integration
def test_v1_auth_register_login_smoke(requires_db):
    suffix = "auth-smoke"
    with TestClient(app) as client:
        reg = client.post(
            "/v1/auth/register",
            json={
                "tenant_name": "Auth Smoke",
                "tenant_slug": suffix,
                "email": f"admin-{suffix}@auth-smoke.example.com",
                "password": "password12345",
            },
        )
        if reg.status_code == 409:
            pytest.skip("tenant already exists from prior run")
        assert reg.status_code == 200, reg.text
        token = reg.json()["access_token"]
        me = client.get(
            "/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me.status_code == 200