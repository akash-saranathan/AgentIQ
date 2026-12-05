"""Runtime configuration read from environment variables.

Secrets (for example LLM_API_KEY) are read here but never returned by any API.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    database_path: Path
    llm_provider: str | None
    llm_model: str | None
    llm_api_key: str | None

    @property
    def provider_configured(self) -> bool:
        """True only when provider, model and key are all present. Never exposes the key."""
        return bool(self.llm_provider and self.llm_model and self.llm_api_key)


def load_settings(env: dict[str, str] | None = None) -> Settings:
    source = os.environ if env is None else env
    db_path = source.get("DATABASE_PATH", "data/agentiq.db")
    path = Path(db_path)
    if not path.is_absolute():
        path = REPO_ROOT / path
    return Settings(
        database_path=path,
        llm_provider=source.get("LLM_PROVIDER") or None,
        llm_model=source.get("LLM_MODEL") or None,
        llm_api_key=source.get("LLM_API_KEY") or None,
    )
