"""Locust smoke: health + login + list returns.

Run (optional):
  pip install locust
  locust -f load/locustfile.py --host http://localhost:8000
"""

from __future__ import annotations

import os

from locust import HttpUser, between, task


class ArrSmokeUser(HttpUser):
    wait_time = between(1, 3)
    token: str | None = None

    def on_start(self) -> None:
        self.tenant_slug = os.environ.get("LOCUST_TENANT_SLUG", "demo")
        self.email = os.environ.get("LOCUST_EMAIL", "admin@demo.test")
        self.password = os.environ.get("LOCUST_PASSWORD", "password12345")

    @task(3)
    def health(self) -> None:
        self.client.get("/health", name="/health")

    @task(2)
    def ready(self) -> None:
        self.client.get("/ready", name="/ready")

    @task(2)
    def login(self) -> None:
        res = self.client.post(
            "/v1/auth/login",
            json={
                "email": self.email,
                "password": self.password,
                "tenant_slug": self.tenant_slug,
            },
            name="/v1/auth/login",
        )
        if res.status_code == 200:
            self.token = res.json().get("access_token")

    @task(1)
    def list_returns(self) -> None:
        if not self.token:
            self.login()
        if not self.token:
            return
        self.client.get(
            "/v1/returns",
            headers={"Authorization": f"Bearer {self.token}"},
            name="/v1/returns",
        )