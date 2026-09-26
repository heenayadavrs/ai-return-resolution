"""API smoke tests — health endpoint shape (no DB required for assertion)."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_shape():
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        body = res.json()
        assert "status" in body
        assert "database" in body
        assert "model_loaded" in body
