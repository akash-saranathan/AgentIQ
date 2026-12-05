"""FastAPI application factory."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from backend.app import __version__
from backend.app.agents.gemini_provider import build_provider
from backend.app.api.conversations import router as conversations_router
from backend.app.api.evaluation import router as evaluation_router
from backend.app.api.review import router as review_router
from backend.app.api.health import router as health_router
from backend.app.api.trace import router as trace_router
from backend.app.config import Settings, load_settings
from backend.app.storage.db import connect, migrate


def create_app(settings: Settings | None = None, run_migrations: bool = True, provider: Any = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="AgentIQ Agent Evaluation Platform", version=__version__)
    app.state.settings = settings
    # Tests inject a double; otherwise the live provider comes from settings (None when not configured).
    app.state.provider = provider or build_provider(settings.llm_provider, settings.llm_model, settings.llm_api_key)
    # The judge is a separate invocation. Only a provider that implements judge() can act as one.
    app.state.judge = app.state.provider if hasattr(app.state.provider, "judge") else None

    if run_migrations:
        conn = connect(settings.database_path)
        try:
            migrate(conn)
        finally:
            conn.close()

    app.include_router(health_router)
    app.include_router(conversations_router)
    app.include_router(trace_router)
    app.include_router(evaluation_router)
    app.include_router(review_router)
    return app
