"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from backend.app import __version__
from backend.app.agents.gemini_provider import build_provider
from backend.app.api.analytics import router as analytics_router
from backend.app.api.consistency import router as consistency_router
from backend.app.api.conversations import router as conversations_router
from backend.app.api.evaluation import router as evaluation_router
from backend.app.api.gold import router as gold_router
from backend.app.api.review import router as review_router
from backend.app.api.test_agents import router as test_agents_router
from backend.app.api.test_runs import router as test_runs_router
from backend.app.api.demo import router as demo_router
from backend.app.api.health import router as health_router
from backend.app.api.trace import router as trace_router
from backend.app.config import Settings, load_settings
from backend.app.storage.db import connect, migrate
from backend.app.test_runs.runner import LiveModels, RunExecutor, recover_interrupted


def create_app(settings: Settings | None = None, run_migrations: bool = True, provider: Any = None,
               customer: Any = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        app.state.run_executor.shutdown()

    app = FastAPI(title="AgentIQ Agent Evaluation Platform", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    # Tests inject a double; otherwise the live provider comes from settings (None when not configured).
    app.state.provider = provider or build_provider(settings.llm_provider, settings.llm_model, settings.llm_api_key)
    # The judge is a separate invocation. Only a provider that implements judge() can act as one.
    app.state.judge = app.state.provider if hasattr(app.state.provider, "judge") else None
    # Agent 2 (test customer) uses the same configured model through its own no-tools call.
    app.state.customer = customer or (app.state.provider if hasattr(app.state.provider, "customer_turn") else None)

    # Agent-to-agent runs (Tab 5) use the same three model roles, at most two runs at a time.
    app.state.live_models = LiveModels(agent=app.state.provider, customer=app.state.customer, judge=app.state.judge)
    app.state.run_executor = RunExecutor(settings.database_path, app.state.live_models)

    if run_migrations:
        conn = connect(settings.database_path)
        try:
            migrate(conn)
            # Runs a previous process left unfinished cannot resume; they are marked as interrupted.
            recover_interrupted(conn)
        finally:
            conn.close()

    app.include_router(health_router)
    app.include_router(conversations_router)
    app.include_router(trace_router)
    app.include_router(evaluation_router)
    app.include_router(review_router)
    app.include_router(gold_router)
    app.include_router(consistency_router)
    app.include_router(test_agents_router)
    app.include_router(test_runs_router)
    app.include_router(analytics_router)
    app.include_router(demo_router)
    return app
