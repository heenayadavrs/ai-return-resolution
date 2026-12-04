"""Typed settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Return Resolution Engine"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = False

    database_url: str = "postgresql+psycopg://arr:arr@localhost:5433/arr"
    database_app_user: str = "arr_app"
    database_app_password: str = "arr_app"
    # Owner URL used by migrations / bootstrap only
    database_owner_url: str | None = None

    redis_url: str = "redis://localhost:6379/0"
    analysis_stream: str = "arr:analysis"
    analysis_group: str = "arr-workers"
    analysis_consumer: str = "worker-1"

    storage_backend: str = "local"  # local | minio (S3-compatible)
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minio"
    minio_secret_key: str = "minio12345"
    minio_bucket: str = "returns"
    minio_secure: bool = False
    upload_max_bytes: int = 5 * 1024 * 1024
    upload_allowed_types: str = "image/jpeg,image/png,image/webp"
    local_upload_dir: Path = ROOT / "data" / "uploads"

    jwt_secret: str = "dev-change-me-use-a-long-random-secret"
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 14

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )

    clip_model: str = "ViT-B-32"
    clip_pretrained: str = "laion2b_s34b_b79k"
    use_fake_vision: bool = False

    rate_limit_per_user_per_minute: int = 120
    rate_limit_per_tenant_per_minute: int = 600

    otel_enabled: bool = False
    otel_service_name: str = "arr-api"
    metrics_enabled: bool = True

    circuit_failure_threshold: int = 5
    circuit_recovery_seconds: float = 30.0
    job_max_attempts: int = 5

    catalog_dir: Path = ROOT / "data" / "catalog"
    evidence_dir: Path = ROOT / "data" / "evidence"
    config_dir: Path = Path(__file__).resolve().parents[2] / "config"

    @property
    def owner_url(self) -> str:
        return self.database_owner_url or self.database_url

    @property
    def app_database_url(self) -> str:
        """URL for the non-owner role that is subject to RLS."""
        # postgresql+psycopg://arr:arr@host/db → swap user/password
        url = self.database_url
        if "://" not in url:
            return url
        scheme, rest = url.split("://", 1)
        if "@" not in rest:
            return url
        creds, hostpart = rest.split("@", 1)
        return (
            f"{scheme}://{self.database_app_user}:{self.database_app_password}@{hostpart}"
        )

    @property
    def allowed_content_types(self) -> set[str]:
        return {t.strip() for t in self.upload_allowed_types.split(",") if t.strip()}


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.catalog_dir.mkdir(parents=True, exist_ok=True)
    settings.evidence_dir.mkdir(parents=True, exist_ok=True)
    return settings
