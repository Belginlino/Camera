"""FastAPI application entry point for the AI CCTV Surveillance Platform."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import analytics, auth, cameras, events, notifications, recordings, settings, ws, zones
from app.core.config import AppSettings, DVRConfig, PROJECT_ROOT
from app.db.base import Base
from app.db.init_db import seed_database
from app.db.session import SessionLocal, engine as db_engine
from app.services.surveillance_engine import SurveillanceEngine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("cctv.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB schema/seeds, bind WS loop, and start the SurveillanceEngine."""
    Base.metadata.create_all(bind=db_engine)
    with SessionLocal() as db:
        seed_database(db)

    surveillance = SurveillanceEngine(dvr_config=DVRConfig.from_env())
    surveillance.broadcaster.bind_loop(asyncio.get_running_loop())
    app.state.engine = surveillance
    surveillance.start()

    try:
        yield
    finally:
        surveillance.stop()


def create_app() -> FastAPI:
    app_settings = AppSettings.from_env()
    app = FastAPI(
        title="Smart CCTV Surveillance API",
        version="1.0.0",
        description="Real-time Hikvision DVR AI surveillance, motion detection, and event platform.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins + ["http://localhost", "capacitor://localhost"],
        allow_origin_regex=r"^https?://(192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|100\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+|localhost|127\.0\.0\.1|[a-zA-Z0-9-]+\.vercel\.app|[a-zA-Z0-9-]+\.ts\.net)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(cameras.router)
    app.include_router(events.router)
    app.include_router(analytics.router)
    app.include_router(notifications.router)
    app.include_router(recordings.router)
    app.include_router(settings.router)
    app.include_router(zones.router)
    app.include_router(ws.router)

    # Serve built React UI from SENTINEL_FRONTEND_DIST (packaged) or frontend/dist (dev)
    frontend_dist = Path(
        os.getenv("SENTINEL_FRONTEND_DIST", str(PROJECT_ROOT / "frontend" / "dist"))
    ).resolve()
    if (frontend_dist / "index.html").exists():
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            candidate = (frontend_dist / full_path).resolve()
            if full_path and candidate.is_file() and frontend_dist in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(frontend_dist / "index.html")

    return app


app = create_app()
