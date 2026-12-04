"""FastAPI application entrypoint (v1 platform)."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.core.db import owner_engine, ping_db
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RateLimitMiddleware, RequestIdMiddleware
from app.core.observability import setup_metrics, setup_tracing
from app.core.settings import get_settings
from app.domains.ai.router import router as ai_v1_router
from app.domains.api import v1_router

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.evidence_dir.mkdir(parents=True, exist_ok=True)
    settings.catalog_dir.mkdir(parents=True, exist_ok=True)
    if settings.use_fake_vision:
        logger.info("Vision provider: FakeVisionProvider")
    else:
        try:
            from app.scoring import load_model

            load_model()
            logger.info("Vision provider: OpenClipProvider loaded")
        except Exception as exc:
            logger.warning("Model load deferred: %s", exc)
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

register_exception_handlers(app)
setup_tracing(app)
setup_metrics(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestIdMiddleware)

app.include_router(v1_router)
app.include_router(ai_v1_router)

# Legacy MVP routes (unauthenticated) kept for demo compatibility during upgrade.
try:
    from app.routers import returns as legacy_returns

    app.include_router(legacy_returns.router)
except Exception as exc:  # pragma: no cover
    logger.warning("Legacy /api router not mounted: %s", exc)

settings.catalog_dir.mkdir(parents=True, exist_ok=True)
settings.evidence_dir.mkdir(parents=True, exist_ok=True)
app.mount("/files/catalog", StaticFiles(directory=str(settings.catalog_dir)), name="catalog")
app.mount("/files/evidence", StaticFiles(directory=str(settings.evidence_dir)), name="evidence")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict:
    db_ok = ping_db()
    redis_ok = True
    try:
        import redis as redis_lib

        redis_lib.from_url(settings.redis_url).ping()
    except Exception:
        redis_ok = False

    migrations_ok = True
    try:
        with owner_engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM alembic_version"))
    except Exception:
        # Fresh boots may not have run migrations yet.
        migrations_ok = False

    status = "ready" if db_ok and redis_ok else "not_ready"
    code_body = {
        "status": status,
        "database": "ok" if db_ok else "unavailable",
        "redis": "ok" if redis_ok else "unavailable",
        "migrations": "ok" if migrations_ok else "pending",
    }
    return code_body
