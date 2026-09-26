import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import get_settings
from app.db import engine, init_db
from app.routers import returns
from app.schemas import HealthResponse
from app.scoring import is_model_loaded, load_model

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.evidence_dir.mkdir(parents=True, exist_ok=True)
    try:
        init_db()
        logger.info("Database initialized")
    except Exception as exc:
        logger.warning("Database init deferred: %s", exc)
    try:
        load_model()
    except Exception as exc:
        logger.warning("Model load deferred (scoring will retry on demand): %s", exc)
    yield


app = FastAPI(
    title="AI Return Resolution Engine",
    version="0.1.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(returns.router)

settings.catalog_dir.mkdir(parents=True, exist_ok=True)
settings.evidence_dir.mkdir(parents=True, exist_ok=True)
app.mount("/files/catalog", StaticFiles(directory=str(settings.catalog_dir)), name="catalog")
app.mount("/files/evidence", StaticFiles(directory=str(settings.evidence_dir)), name="evidence")


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    db_status = "ok"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"
    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        database=db_status,
        model_loaded=is_model_loaded(),
    )
