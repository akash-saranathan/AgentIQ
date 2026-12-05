"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI

from backend.app import __version__
from backend.app.api.health import router as health_router
from backend.app.config import Settings, load_settings
from backend.app.storage.db import connect, migrate


def create_app(settings: Settings | None = None, run_migrations: bool = True) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="AgentIQ Agent Evaluation Platform", version=__version__)
    app.state.settings = settings

    if run_migrations:
        conn = connect(settings.database_path)
        try:
            migrate(conn)
        finally:
            conn.close()

    app.include_router(health_router)
    return app
