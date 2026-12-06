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


def read_dotenv(path: Path = REPO_ROOT / ".env") -> dict[str, str]:
    """Minimal KEY=VALUE reader for the git-ignored .env file. No dependency; blank and # lines are skipped."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_settings(env: dict[str, str] | None = None) -> Settings:
    # Real environment variables win over .env; .env is only read when no explicit mapping is passed.
    source = dict(read_dotenv()) if env is None else {}
    source.update(os.environ if env is None else env)
    db_path = source.get("DATABASE_PATH", "data/agentiq.db")
    path = Path(db_path)
    if not path.is_absolute():
        path = REPO_ROOT / path
    # LLM_OFFLINE=1 runs without the model even when .env holds a key: needed for the offline browser tests, since
    # PowerShell cannot set a variable to an empty value (assigning "" deletes it, so the key in .env would win).
    offline = source.get("LLM_OFFLINE", "").strip().lower() in ("1", "true", "yes")
    return Settings(
        database_path=path,
        llm_provider=source.get("LLM_PROVIDER") or None,
        llm_model=source.get("LLM_MODEL") or None,
        llm_api_key=None if offline else (source.get("LLM_API_KEY") or "").strip() or None,
    )
