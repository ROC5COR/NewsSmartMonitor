"""
Application entry point.
Initializes database, starts the background scheduler, and serves the FastAPI app.
"""
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.background import BackgroundScheduler

from backend.database import init_db
from backend.api.routes import router
from backend.utils.config import load_config, get_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------

scheduler = BackgroundScheduler()


def _pipeline_job() -> None:
    """Full ingestion + processing pipeline run (called by scheduler)."""
    from backend.services.ingestion import run_ingestion
    from backend.services.clustering import run_clustering
    from backend.services.classification import run_classification
    from backend.services.analysis import run_analysis
    from backend.services.llm_enrichment import run_llm_enrichment

    logger.info("Scheduler: starting pipeline run")
    try:
        run_ingestion()
        run_clustering()
        run_classification()
        run_analysis()
        run_llm_enrichment()          # no-op when LLM is disabled
        logger.info("Scheduler: pipeline complete")
    except Exception as exc:
        logger.error("Scheduler: pipeline error — %s", exc, exc_info=True)


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = get_config()
    db_path = cfg.get("database", {}).get("path", "data/newsmonitor.db")
    init_db(db_path)
    logger.info("Database initialized at %s", db_path)

    interval_minutes: int = cfg.get("ingestion", {}).get("interval_minutes", 15)
    scheduler.add_job(_pipeline_job, "interval", minutes=interval_minutes, id="pipeline")
    scheduler.start()
    logger.info("Scheduler started — interval: %d min", interval_minutes)

    # Run one pass immediately at startup
    threading.Thread(target=_pipeline_job, daemon=True).start()

    yield

    scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

def create_app() -> FastAPI:
    load_config()
    cfg = get_config()
    cors_origins = cfg.get("api", {}).get("cors_origins", ["*"])

    app = FastAPI(
        title="News Smart Monitor",
        description="Lightweight intelligence news monitoring system",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)

    @app.get("/", include_in_schema=False)
    async def root():
        return {"message": "News Smart Monitor API — see /docs or use the React UI on port 3000"}

    return app


app = create_app()


if __name__ == "__main__":
    cfg = get_config()
    api_cfg = cfg.get("api", {})
    uvicorn.run(
        "main:app",
        host=api_cfg.get("host", "0.0.0.0"),
        port=api_cfg.get("port", 8000),
        reload=False,
        log_level="info",
    )
