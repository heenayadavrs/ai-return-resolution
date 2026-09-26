from functools import lru_cache
from pathlib import Path

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://arr:arr@localhost:5433/arr"
    catalog_dir: Path = ROOT / "data" / "catalog"
    evidence_dir: Path = ROOT / "data" / "evidence"
    config_dir: Path = BACKEND / "config"
    clip_model: str = "ViT-B-32"
    clip_pretrained: str = "laion2b_s34b_b79k"
    max_image_bytes: int = 8 * 1024 * 1024
    allowed_image_types: set[str] = {"image/jpeg", "image/png", "image/webp"}
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:3002",
        "http://localhost:3003",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
        "http://127.0.0.1:3002",
        "http://127.0.0.1:3003",
    ]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.evidence_dir.mkdir(parents=True, exist_ok=True)
    settings.catalog_dir.mkdir(parents=True, exist_ok=True)
    return settings


def load_thresholds() -> dict:
    path = get_settings().config_dir / "thresholds.yaml"
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_damage_prompts() -> dict:
    path = get_settings().config_dir / "damage_prompts.yaml"
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)
