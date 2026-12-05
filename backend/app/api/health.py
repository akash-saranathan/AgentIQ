"""Health endpoint: app readiness, DB status and provider configuration. Never returns secrets."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from backend.app.storage.db import connect

router = APIRouter(prefix="/api")


class DatabaseStatus(BaseModel):
    reachable: bool
    schema_version: int | None
    error: str | None = None


class ProviderStatus(BaseModel):
    configured: bool
    provider: str | None
    model: str | None


class HealthResponse(BaseModel):
    status: str
    version: str
    database: DatabaseStatus
    provider: ProviderStatus


def _database_status(database_path) -> DatabaseStatus:
    try:
        conn = connect(database_path)
        try:
            row = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
            return DatabaseStatus(reachable=True, schema_version=row[0])
        finally:
            conn.close()
    except Exception as exc:  # report a generic reason; do not leak paths or secrets
        return DatabaseStatus(reachable=False, schema_version=None, error=type(exc).__name__)


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    settings = request.app.state.settings
    database = _database_status(settings.database_path)
    status = "ok" if database.reachable else "degraded"
    return HealthResponse(
        status=status,
        version=request.app.version,
        database=database,
        provider=ProviderStatus(
            configured=settings.provider_configured,
            provider=settings.llm_provider,
            model=settings.llm_model,
        ),
    )
